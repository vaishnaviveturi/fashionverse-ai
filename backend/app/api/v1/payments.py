"""Razorpay test-mode checkout, verification, webhooks, and admin refunds."""

from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from datetime import datetime, timezone
from typing import Any

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import get_settings
from app.core.security import get_current_user, require_role
from app.db.database import get_conn

router = APIRouter(tags=["Payments"])
admin_only = require_role("admin", "super_admin")
RAZORPAY_API = "https://api.razorpay.com/v1"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _provider_config() -> tuple[str, str]:
    settings = get_settings()
    if settings.razorpay_mode != "test":
        raise HTTPException(status_code=503, detail="Only Razorpay test mode is enabled for this application.")
    if not settings.razorpay_key_id or not settings.razorpay_key_secret:
        raise HTTPException(status_code=503, detail="Razorpay test credentials are not configured. No payment was created.")
    return settings.razorpay_key_id, settings.razorpay_key_secret


def _provider_request(method: str, path: str, *, json_body: dict[str, Any] | None = None) -> dict[str, Any]:
    key_id, key_secret = _provider_config()
    try:
        with httpx.Client(timeout=httpx.Timeout(12.0, connect=4.0), auth=(key_id, key_secret)) as client:
            response = client.request(method, f"{RAZORPAY_API}{path}", json=json_body)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="The payment provider could not be reached. Check payment status before retrying.") from exc
    if response.status_code >= 400:
        # Do not forward provider response bodies, which can contain request details.
        raise HTTPException(status_code=502, detail=f"The payment provider rejected the request (HTTP {response.status_code}).")
    try:
        return response.json()
    except ValueError as exc:
        raise HTTPException(status_code=502, detail="The payment provider returned an unreadable response.") from exc


class CheckoutCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    address_id: str = Field(min_length=1, max_length=80)
    shipping_method: str = Field(default="standard", min_length=2, max_length=40, pattern=r"^[a-zA-Z0-9 _-]+$")
    idempotency_key: str = Field(min_length=16, max_length=100, pattern=r"^[a-zA-Z0-9_-]+$")
    coupon_code: str | None = Field(default=None, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")


class PaymentVerify(BaseModel):
    model_config = ConfigDict(extra="forbid")

    razorpay_order_id: str = Field(min_length=5, max_length=100)
    razorpay_payment_id: str = Field(min_length=5, max_length=100)
    razorpay_signature: str = Field(min_length=32, max_length=256)


class RefundRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=300)
    amount_paise: int | None = Field(default=None, gt=0)
    idempotency_key: str = Field(min_length=16, max_length=100, pattern=r"^[a-zA-Z0-9_-]+$")


def _public_checkout(payment: Any, order: Any, key_id: str) -> dict[str, Any]:
    return {
        "order_id": order["id"],
        "payment_id": payment["id"],
        "provider_order_id": payment["provider_order_id"],
        "amount_paise": payment["amount_paise"],
        "currency": payment["currency"],
        "key_id": key_id,
        "status": payment["status"],
    }


def _load_cart(conn: Any, user_id: str) -> tuple[list[dict[str, Any]], float]:
    rows = conn.execute(
        """SELECT c.id AS cart_item_id, c.product_id, c.variant_id, c.selected_size,
                  c.selected_colour, c.quantity, p.title, p.price_amount,
                  p.discounted_price_amount, p.stock_qty, p.is_sample_data, p.owner_user_id
           FROM cart_items c JOIN products p ON p.id = c.product_id
           WHERE c.user_id = ? ORDER BY c.created_at""",
        (user_id,),
    ).fetchall()
    items: list[dict[str, Any]] = []
    subtotal = 0.0
    for row in rows:
        if row["owner_user_id"] and row["owner_user_id"] != user_id:
            raise HTTPException(status_code=404, detail="A cart item is no longer available.")
        if row["is_sample_data"]:
            raise HTTPException(status_code=409, detail=f"{row['title']} is a catalog sample and cannot be purchased.")
        price = row["discounted_price_amount"] if row["discounted_price_amount"] is not None else row["price_amount"]
        if price is None or price <= 0:
            raise HTTPException(status_code=409, detail=f"{row['title']} has no validated purchase price.")
        if row["stock_qty"] < row["quantity"]:
            raise HTTPException(status_code=409, detail=f"There is not enough stock for {row['title']}.")
        line_total = round(float(price) * int(row["quantity"]), 2)
        subtotal += line_total
        items.append({
            "cart_item_id": row["cart_item_id"],
            "product_id": row["product_id"],
            "variant_id": row["variant_id"],
            "title": row["title"],
            "selected_size": row["selected_size"],
            "selected_colour": row["selected_colour"],
            "quantity": row["quantity"],
            "unit_price_inr": float(price),
            "line_total_inr": line_total,
        })
    if not items:
        raise HTTPException(status_code=400, detail="Your shopping bag is empty.")
    return items, round(subtotal, 2)


def _coupon_discount(conn: Any, code: str | None, subtotal: float, now: str) -> tuple[str | None, float]:
    if not code:
        return None, 0.0
    normalized = code.strip().upper()
    coupon = conn.execute("SELECT * FROM coupons WHERE code = ?", (normalized,)).fetchone()
    if not coupon or not coupon["enabled"]:
        raise HTTPException(status_code=400, detail="Coupon code is invalid or inactive.")
    if coupon["starts_at"] and coupon["starts_at"] > now:
        raise HTTPException(status_code=400, detail="Coupon is not active yet.")
    if coupon["expires_at"] and coupon["expires_at"] < now:
        raise HTTPException(status_code=400, detail="Coupon has expired.")
    if coupon["usage_limit"] is not None and coupon["usage_count"] >= coupon["usage_limit"]:
        raise HTTPException(status_code=400, detail="Coupon usage limit has been reached.")
    if subtotal < coupon["minimum_order_inr"]:
        raise HTTPException(status_code=400, detail="Cart does not meet the coupon minimum.")
    if coupon["discount_type"] == "percent":
        discount = subtotal * (coupon["discount_value"] / 100.0)
        if coupon["maximum_discount_inr"] is not None:
            discount = min(discount, coupon["maximum_discount_inr"])
    else:
        discount = coupon["discount_value"]
    return normalized, round(min(discount, subtotal), 2)


def _expire_stale_pending_checkouts() -> None:
    """Release local stock reservations after 15 minutes when another checkout arrives."""
    from datetime import timedelta

    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=15)).isoformat()
    now = _now_iso()
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        rows = conn.execute(
            "SELECT * FROM payments WHERE status IN ('created', 'authorized') AND created_at < ?", (cutoff,)
        ).fetchall()
        for payment in rows:
            items = conn.execute("SELECT * FROM order_items WHERE order_id = ?", (payment["order_id"],)).fetchall()
            for item in items:
                if item["variant_id"]:
                    conn.execute("UPDATE product_variants SET stock_qty = stock_qty + ? WHERE id = ?", (item["quantity"], item["variant_id"]))
                else:
                    conn.execute("UPDATE products SET stock_qty = stock_qty + ? WHERE id = ?", (item["quantity"], item["product_id"]))
                conn.execute(
                    """INSERT INTO inventory_movements
                       (id, product_id, variant_id, quantity_delta, reason, order_id, created_at)
                       VALUES (?, ?, ?, ?, 'checkout_reservation_expired', ?, ?)""",
                    (str(uuid.uuid4()), item["product_id"], item["variant_id"], item["quantity"], payment["order_id"], now),
                )
            order = conn.execute("SELECT coupon_code FROM orders WHERE id = ?", (payment["order_id"],)).fetchone()
            if order and order["coupon_code"]:
                conn.execute("UPDATE coupons SET usage_count = MAX(usage_count - 1, 0) WHERE code = ?", (order["coupon_code"],))
            conn.execute("UPDATE payments SET status = 'expired', updated_at = ? WHERE id = ?", (now, payment["id"]))
            conn.execute("UPDATE orders SET status = 'payment_expired', payment_status = 'expired' WHERE id = ?", (payment["order_id"],))


def _mark_captured(provider_order_id: str, provider_payment_id: str, amount: int, currency: str) -> dict[str, Any]:
    now = _now_iso()
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        payment = conn.execute(
            "SELECT * FROM payments WHERE provider_order_id = ?", (provider_order_id,)
        ).fetchone()
        if not payment:
            raise HTTPException(status_code=404, detail="Payment order not found.")
        if payment["amount_paise"] != amount or payment["currency"] != currency:
            raise HTTPException(status_code=409, detail="Provider payment amount does not match the order.")
        if payment["status"] == "captured":
            if payment["provider_payment_id"] != provider_payment_id:
                raise HTTPException(status_code=409, detail="This order is already associated with another payment.")
            return {"ok": True, "status": "captured", "order_id": payment["order_id"]}
        if payment["status"] in {"failed", "refunded", "expired"}:
            raise HTTPException(status_code=409, detail="This payment can no longer be completed.")
        conn.execute(
            "UPDATE payments SET provider_payment_id = ?, status = 'captured', signature_verified = 1, updated_at = ? WHERE id = ?",
            (provider_payment_id, now, payment["id"]),
        )
        conn.execute(
            "UPDATE orders SET status = 'confirmed', payment_status = 'paid' WHERE id = ?",
            (payment["order_id"],),
        )
        conn.execute(
            """INSERT INTO notifications (id, user_id, channel, title, body, is_read, created_at)
               VALUES (?, ?, 'in_app', ?, ?, 0, ?)""",
            (str(uuid.uuid4()), payment["user_id"], f"Order confirmed — {payment['order_id']}",
             "Your payment was confirmed and the order is ready for fulfilment.", now),
        )
    return {"ok": True, "status": "captured", "order_id": payment["order_id"]}


def _release_failed_payment(provider_order_id: str, now: str) -> None:
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        payment = conn.execute(
            "SELECT * FROM payments WHERE provider_order_id = ?", (provider_order_id,)
        ).fetchone()
        if not payment or payment["status"] in {"captured", "failed", "expired"}:
            return
        items = conn.execute("SELECT * FROM order_items WHERE order_id = ?", (payment["order_id"],)).fetchall()
        for item in items:
            if item["variant_id"]:
                conn.execute("UPDATE product_variants SET stock_qty = stock_qty + ? WHERE id = ?", (item["quantity"], item["variant_id"]))
            else:
                conn.execute("UPDATE products SET stock_qty = stock_qty + ? WHERE id = ?", (item["quantity"], item["product_id"]))
            conn.execute(
                """INSERT INTO inventory_movements
                   (id, product_id, variant_id, quantity_delta, reason, actor_user_id, order_id, created_at)
                   VALUES (?, ?, ?, ?, 'payment_failed_stock_released', NULL, ?, ?)""",
                (str(uuid.uuid4()), item["product_id"], item["variant_id"], item["quantity"], payment["order_id"], now),
            )
        conn.execute("UPDATE payments SET status = 'failed', updated_at = ? WHERE id = ?", (now, payment["id"]))
        conn.execute("UPDATE orders SET status = 'payment_failed', payment_status = 'failed' WHERE id = ?", (payment["order_id"],))
        order = conn.execute("SELECT coupon_code FROM orders WHERE id = ?", (payment["order_id"],)).fetchone()
        if order and order["coupon_code"]:
            conn.execute("UPDATE coupons SET usage_count = MAX(usage_count - 1, 0) WHERE code = ?", (order["coupon_code"],))


@router.post("/payments/checkout", status_code=201)
def create_payment_order(payload: CheckoutCreate, user: dict = Depends(get_current_user)) -> dict[str, Any]:
    key_id, key_secret = _provider_config()
    _expire_stale_pending_checkouts()
    idempotency_key = hashlib.sha256(f"{user['id']}:{payload.idempotency_key}".encode()).hexdigest()
    with get_conn() as conn:
        existing = conn.execute(
            """SELECT p.*, o.id AS local_order_id FROM payments p JOIN orders o ON o.id = p.order_id
               WHERE o.idempotency_key = ? AND o.user_id = ?""",
            (idempotency_key, user["id"]),
        ).fetchone()
        if existing:
            return {
                "order_id": existing["local_order_id"], "payment_id": existing["id"],
                "provider_order_id": existing["provider_order_id"], "amount_paise": existing["amount_paise"],
                "currency": existing["currency"], "key_id": key_id, "status": existing["status"],
            }
        address = conn.execute(
            "SELECT * FROM addresses WHERE id = ? AND user_id = ?", (payload.address_id, user["id"])
        ).fetchone()
        if not address:
            raise HTTPException(status_code=404, detail="Shipping address not found.")
        items, total = _load_cart(conn, user["id"])
        coupon_code, discount = _coupon_discount(conn, payload.coupon_code, total, _now_iso())

    local_order_id = f"FV-{uuid.uuid4().hex[:12].upper()}"
    amount_paise = int(round(max(0.0, total - discount) * 100))
    if amount_paise <= 0:
        raise HTTPException(status_code=400, detail="Checkout total must be greater than zero.")
    provider_order = _provider_request("POST", "/orders", json_body={
        "amount": amount_paise,
        "currency": "INR",
        "receipt": local_order_id,
        "notes": {"fashionverse_order_id": local_order_id},
    })
    provider_order_id = provider_order.get("id")
    if not provider_order_id or provider_order.get("amount") != amount_paise or provider_order.get("currency") != "INR":
        raise HTTPException(status_code=502, detail="The payment provider returned an invalid order response.")

    now = _now_iso()
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        duplicate = conn.execute("SELECT id FROM orders WHERE idempotency_key = ?", (idempotency_key,)).fetchone()
        if duplicate:
            payment = conn.execute("SELECT * FROM payments WHERE order_id = ?", (duplicate["id"],)).fetchone()
            if payment:
                return _public_checkout(payment, {"id": duplicate["id"]}, key_id)
            raise HTTPException(status_code=409, detail="An order with this request key is already being processed.")
        address = conn.execute(
            "SELECT * FROM addresses WHERE id = ? AND user_id = ?", (payload.address_id, user["id"])
        ).fetchone()
        if not address:
            raise HTTPException(status_code=404, detail="Shipping address not found.")
        current_items, current_total = _load_cart(conn, user["id"])
        checked_coupon, current_discount = _coupon_discount(conn, payload.coupon_code, current_total, _now_iso())
        current_amount = int(round(max(0.0, current_total - current_discount) * 100))
        if current_amount != amount_paise:
            raise HTTPException(status_code=409, detail="Cart total changed. Review your bag and start checkout again.")
        shipping = {key: address[key] for key in ("label", "recipient_name", "address_line", "city", "state", "pincode", "country", "phone")}
        conn.execute(
            """INSERT INTO orders
               (id, user_id, status, total_inr, items_snapshot_json, shipping_address_json,
                payment_mode, created_at, address_id, idempotency_key, payment_status, shipping_method, coupon_code, discount_inr)
               VALUES (?, ?, 'pending_payment', ?, ?, ?, 'razorpay_test', ?, ?, ?, 'pending', ?, ?, ?)""",
            (local_order_id, user["id"], max(0.0, current_total - current_discount), json.dumps(current_items), json.dumps(shipping), now,
             payload.address_id, idempotency_key, payload.shipping_method, checked_coupon, current_discount),
        )
        payment_id = str(uuid.uuid4())
        conn.execute(
            """INSERT INTO payments
               (id, order_id, user_id, provider, provider_order_id, amount_paise, currency, status, created_at, updated_at)
               VALUES (?, ?, ?, 'razorpay', ?, ?, 'INR', 'created', ?, ?)""",
            (payment_id, local_order_id, user["id"], provider_order_id, amount_paise, now, now),
        )
        for item in current_items:
            if item["variant_id"]:
                updated = conn.execute(
                    "UPDATE product_variants SET stock_qty = stock_qty - ? WHERE id = ? AND is_active = 1 AND stock_qty >= ?",
                    (item["quantity"], item["variant_id"], item["quantity"]),
                )
            else:
                updated = conn.execute(
                    "UPDATE products SET stock_qty = stock_qty - ? WHERE id = ? AND is_sample_data = 0 AND stock_qty >= ?",
                    (item["quantity"], item["product_id"], item["quantity"]),
                )
            if updated.rowcount != 1:
                raise HTTPException(status_code=409, detail=f"Stock for {item['title']} changed during checkout. Try again.")
            conn.execute(
                """INSERT INTO order_items
                   (id, order_id, product_id, variant_id, title_snapshot, selected_size,
                    selected_colour, quantity, unit_price_inr, line_total_inr)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (str(uuid.uuid4()), local_order_id, item["product_id"], item["variant_id"], item["title"],
                 item["selected_size"], item["selected_colour"], item["quantity"], item["unit_price_inr"], item["line_total_inr"]),
            )
            conn.execute(
                """INSERT INTO inventory_movements
                   (id, product_id, variant_id, quantity_delta, reason, actor_user_id, order_id, created_at)
                   VALUES (?, ?, ?, ?, 'checkout_stock_reserved', ?, ?, ?)""",
                (str(uuid.uuid4()), item["product_id"], item["variant_id"], -item["quantity"], user["id"], local_order_id, now),
            )
        if checked_coupon:
            used = conn.execute(
                "UPDATE coupons SET usage_count = usage_count + 1 WHERE code = ? AND enabled = 1 AND (usage_limit IS NULL OR usage_count < usage_limit)",
                (checked_coupon,),
            )
            if used.rowcount != 1:
                raise HTTPException(status_code=409, detail="Coupon usage changed during checkout. Review the total and try again.")
        conn.execute("DELETE FROM cart_items WHERE user_id = ?", (user["id"],))
        payment = conn.execute("SELECT * FROM payments WHERE id = ?", (payment_id,)).fetchone()
        order = conn.execute("SELECT id FROM orders WHERE id = ?", (local_order_id,)).fetchone()
    return _public_checkout(payment, order, key_id)


@router.post("/payments/verify")
def verify_payment(payload: PaymentVerify, user: dict = Depends(get_current_user)) -> dict[str, Any]:
    settings = get_settings()
    _provider_config()
    with get_conn() as conn:
        payment = conn.execute(
            "SELECT * FROM payments WHERE provider_order_id = ? AND user_id = ?",
            (payload.razorpay_order_id, user["id"]),
        ).fetchone()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment order not found.")
    expected = hmac.new(
        settings.razorpay_key_secret.encode(),
        f"{payment['provider_order_id']}|{payload.razorpay_payment_id}".encode(),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected, payload.razorpay_signature):
        raise HTTPException(status_code=400, detail="Payment signature verification failed.")
    remote = _provider_request("GET", f"/payments/{payload.razorpay_payment_id}")
    if remote.get("order_id") != payment["provider_order_id"]:
        raise HTTPException(status_code=409, detail="Payment is associated with a different provider order.")
    if remote.get("amount") != payment["amount_paise"] or remote.get("currency") != payment["currency"]:
        raise HTTPException(status_code=409, detail="Provider payment amount does not match the order.")
    if remote.get("status") == "captured":
        return _mark_captured(payment["provider_order_id"], payload.razorpay_payment_id, remote["amount"], remote["currency"])
    if remote.get("status") == "failed":
        _release_failed_payment(payment["provider_order_id"], _now_iso())
        return {"ok": False, "status": "failed", "order_id": payment["order_id"]}
    with get_conn() as conn:
        conn.execute("UPDATE payments SET status = 'authorized', updated_at = ? WHERE id = ? AND status = 'created'", (_now_iso(), payment["id"]))
    return {"ok": True, "status": "authorized", "order_id": payment["order_id"], "message": "Payment is authorized and awaiting capture confirmation."}


@router.post("/payments/webhooks/razorpay")
async def razorpay_webhook(
    request: Request,
    signature: str | None = Header(default=None, alias="X-Razorpay-Signature"),
    event_id: str | None = Header(default=None, alias="x-razorpay-event-id"),
) -> dict[str, Any]:
    settings = get_settings()
    if not settings.razorpay_webhook_secret:
        raise HTTPException(status_code=503, detail="Razorpay webhook verification is not configured.")
    raw = await request.body()
    if not signature or not event_id:
        raise HTTPException(status_code=400, detail="Webhook signature and event ID are required.")
    expected = hmac.new(settings.razorpay_webhook_secret.encode(), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise HTTPException(status_code=400, detail="Webhook signature verification failed.")
    try:
        payload = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=400, detail="Webhook body is not valid JSON.") from exc
    event_type = str(payload.get("event", "unknown"))[:100]
    event = payload.get("payload", {})
    if not isinstance(event, dict):
        raise HTTPException(status_code=400, detail="Webhook payload has an invalid shape.")
    entity = (event.get("payment", {}) or {}).get("entity", {}) or {}
    now = _now_iso()
    digest = hashlib.sha256(raw).hexdigest()
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute("SELECT payload_sha256 FROM payment_webhook_events WHERE event_id = ?", (event_id,)).fetchone()
        if existing:
            if existing["payload_sha256"] != digest:
                raise HTTPException(status_code=409, detail="Webhook event ID was reused with a different payload.")
            return {"ok": True, "duplicate": True}
        provider_order_id = entity.get("order_id")
        if event_type in {"payment.captured", "payment.failed"}:
            if not provider_order_id:
                raise HTTPException(status_code=400, detail="Payment webhook is missing its provider order ID.")
            payment = conn.execute("SELECT * FROM payments WHERE provider_order_id = ?", (provider_order_id,)).fetchone()
            if not payment:
                raise HTTPException(status_code=404, detail="Payment order not found.")
            if event_type == "payment.captured":
                amount = entity.get("amount")
                currency = entity.get("currency")
                provider_payment_id = entity.get("id")
                if not provider_payment_id or amount != payment["amount_paise"] or currency != payment["currency"]:
                    raise HTTPException(status_code=409, detail="Webhook payment details do not match the local order.")
                if payment["status"] not in {"captured", "refunded", "partially_refunded"}:
                    conn.execute(
                        "UPDATE payments SET provider_payment_id = ?, status = 'captured', signature_verified = 1, updated_at = ? WHERE id = ?",
                        (provider_payment_id, now, payment["id"]),
                    )
                    conn.execute("UPDATE orders SET status = 'confirmed', payment_status = 'paid' WHERE id = ?", (payment["order_id"],))
                    conn.execute(
                        """INSERT INTO notifications (id, user_id, channel, title, body, is_read, created_at)
                           VALUES (?, ?, 'in_app', ?, ?, 0, ?)""",
                        (str(uuid.uuid4()), payment["user_id"], f"Order confirmed — {payment['order_id']}",
                         "Your payment was confirmed and the order is ready for fulfilment.", now),
                    )
            elif payment["status"] not in {"captured", "failed", "expired", "refunded", "partially_refunded"}:
                items = conn.execute("SELECT * FROM order_items WHERE order_id = ?", (payment["order_id"],)).fetchall()
                for item in items:
                    if item["variant_id"]:
                        conn.execute("UPDATE product_variants SET stock_qty = stock_qty + ? WHERE id = ?", (item["quantity"], item["variant_id"]))
                    else:
                        conn.execute("UPDATE products SET stock_qty = stock_qty + ? WHERE id = ?", (item["quantity"], item["product_id"]))
                    conn.execute(
                        """INSERT INTO inventory_movements
                           (id, product_id, variant_id, quantity_delta, reason, order_id, created_at)
                           VALUES (?, ?, ?, ?, 'payment_failed_stock_released', ?, ?)""",
                        (str(uuid.uuid4()), item["product_id"], item["variant_id"], item["quantity"], payment["order_id"], now),
                    )
                order = conn.execute("SELECT coupon_code FROM orders WHERE id = ?", (payment["order_id"],)).fetchone()
                if order and order["coupon_code"]:
                    conn.execute("UPDATE coupons SET usage_count = MAX(usage_count - 1, 0) WHERE code = ?", (order["coupon_code"],))
                conn.execute("UPDATE payments SET status = 'failed', updated_at = ? WHERE id = ?", (now, payment["id"]))
                conn.execute("UPDATE orders SET status = 'payment_failed', payment_status = 'failed' WHERE id = ?", (payment["order_id"],))
        conn.execute(
            """INSERT INTO payment_webhook_events
               (event_id, provider, event_type, payload_sha256, received_at, processed_at, processing_status)
               VALUES (?, 'razorpay', ?, ?, ?, ?, 'processed')""",
            (event_id, event_type, digest, now, now),
        )
    return {"ok": True, "duplicate": False}


@router.get("/payments/my")
def list_my_payments(user: dict = Depends(get_current_user)) -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT p.id, p.order_id, p.provider, p.provider_order_id, p.provider_payment_id,
                      p.amount_paise, p.currency, p.status, p.created_at, p.updated_at,
                      o.status AS order_status, o.payment_status
               FROM payments p
               JOIN orders o ON o.id = p.order_id
               WHERE p.user_id = ?
               ORDER BY p.created_at DESC
               LIMIT 50""",
            (user["id"],),
        ).fetchall()
    return {"items": [dict(row) for row in rows]}


@router.get("/admin/payments")
def admin_list_payments(admin: dict = Depends(admin_only)) -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT p.id, p.order_id, p.provider_order_id, p.provider_payment_id, p.amount_paise,
                      p.currency, p.status, p.created_at, o.user_id
               FROM payments p JOIN orders o ON o.id = p.order_id ORDER BY p.created_at DESC LIMIT 100"""
        ).fetchall()
    return {"items": [dict(row) for row in rows]}


@router.post("/admin/payments/{payment_id}/refund")
def refund_payment(payment_id: str, payload: RefundRequest, admin: dict = Depends(admin_only)) -> dict[str, Any]:
    key_id, key_secret = _provider_config()
    request_key = hashlib.sha256(f"{admin['id']}:{payload.idempotency_key}".encode()).hexdigest()
    with get_conn() as conn:
        payment = conn.execute("SELECT * FROM payments WHERE id = ?", (payment_id,)).fetchone()
        if not payment:
            raise HTTPException(status_code=404, detail="Payment not found.")
        if payment["status"] not in {"captured", "partially_refunded"}:
            raise HTTPException(status_code=409, detail="Only captured payments can be refunded.")
        previous = conn.execute(
            "SELECT * FROM payment_refunds WHERE id = ?", (request_key,)
        ).fetchone()
        if previous:
            return {"refund_id": previous["id"], "provider_refund_id": previous["provider_refund_id"], "status": previous["status"]}
        refunded = conn.execute(
            "SELECT COALESCE(SUM(amount_paise), 0) FROM payment_refunds WHERE payment_id = ? AND status IN ('pending', 'processed')",
            (payment_id,),
        ).fetchone()[0]
        amount = payload.amount_paise or (payment["amount_paise"] - refunded)
        if amount <= 0 or amount + refunded > payment["amount_paise"]:
            raise HTTPException(status_code=400, detail="Refund amount exceeds the remaining captured balance.")
        conn.execute(
            """INSERT INTO payment_refunds
               (id, payment_id, amount_paise, status, reason, created_by, created_at, updated_at)
               VALUES (?, ?, ?, 'pending', ?, ?, ?, ?)""",
            (request_key, payment_id, amount, payload.reason.strip(), admin["id"], _now_iso(), _now_iso()),
        )
    # Persist the intent before contacting the provider. If the connection times out,
    # leave it pending for manual reconciliation instead of risking a duplicate refund.
    try:
        with httpx.Client(timeout=httpx.Timeout(12.0, connect=4.0), auth=(key_id, key_secret)) as client:
            response = client.post(
                f"{RAZORPAY_API}/payments/{payment['provider_payment_id']}/refund",
                json={"amount": amount, "notes": {"reason": payload.reason[:200], "fashionverse_refund_id": request_key}},
            )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Refund status is pending provider reconciliation; do not submit it again with a new key.") from exc
    if response.status_code >= 400:
        with get_conn() as conn:
            conn.execute("UPDATE payment_refunds SET status = 'failed', updated_at = ? WHERE id = ?", (_now_iso(), request_key))
        raise HTTPException(status_code=502, detail=f"The payment provider rejected the refund (HTTP {response.status_code}).")
    try:
        result = response.json()
    except ValueError as exc:
        raise HTTPException(status_code=502, detail="Refund status is pending provider reconciliation; response could not be read.") from exc
    with get_conn() as conn:
        conn.execute(
            "UPDATE payment_refunds SET provider_refund_id = ?, status = ?, updated_at = ? WHERE id = ?",
            (result.get("id"), result.get("status", "pending"), _now_iso(), request_key),
        )
        refunded_total = refunded + amount
        status = "refunded" if result.get("status") == "processed" and refunded_total >= payment["amount_paise"] else "partially_refunded" if result.get("status") == "processed" else payment["status"]
        if status in {"refunded", "partially_refunded"}:
            conn.execute("UPDATE payments SET status = ?, updated_at = ? WHERE id = ?", (status, _now_iso(), payment_id))
        if status == "refunded":
            conn.execute("UPDATE orders SET payment_status = 'refunded' WHERE id = ?", (payment["order_id"],))
            conn.execute("UPDATE orders SET status = 'cancelled' WHERE id = ? AND status = 'cancellation_requested'", (payment["order_id"],))
    return {"refund_id": request_key, "provider_refund_id": result.get("id"), "status": result.get("status", "pending")}
