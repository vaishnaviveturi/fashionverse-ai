"""Wishlist, shopping bag, orders, and notifications endpoints."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.api.v1.catalog import serialize_product
from app.core.config import get_settings
from app.core.security import get_current_user
from app.db.database import get_conn
from app.services.notifications.adapters import ChannelType, dispatch_notification

router = APIRouter(tags=["Commerce & Notifications"])


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class CartAddRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str
    selected_size: str | None = "M"
    selected_colour: str | None = None
    quantity: int = Field(default=1, ge=1, le=20)


class CartUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity: int = Field(ge=1, le=20)


class AddressRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(default="Home", min_length=2, max_length=40)
    recipient_name: str = Field(min_length=2, max_length=120)
    address_line: str = Field(min_length=5, max_length=300)
    city: str = Field(min_length=2, max_length=80)
    state: str = Field(default="", max_length=80)
    pincode: str = Field(min_length=4, max_length=12, pattern=r"^[A-Za-z0-9 -]+$")
    country: str = Field(default="India", min_length=2, max_length=80)
    phone: str = Field(min_length=7, max_length=20, pattern=r"^[+0-9 ()-]+$")
    is_default: bool = False


# --- Customer address book ---

@router.get("/addresses")
def list_addresses(user: dict = Depends(get_current_user)) -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT id, label, recipient_name, address_line, city, state, pincode,
                      country, phone, is_default, created_at, updated_at
               FROM addresses WHERE user_id = ? ORDER BY is_default DESC, updated_at DESC""",
            (user["id"],),
        ).fetchall()
    return {"items": [dict(row) for row in rows]}


@router.post("/addresses", status_code=201)
def create_address(payload: AddressRequest, user: dict = Depends(get_current_user)) -> dict[str, Any]:
    now = _now_iso()
    address_id = str(uuid.uuid4())
    with get_conn() as conn:
        count = conn.execute("SELECT COUNT(*) FROM addresses WHERE user_id = ?", (user["id"],)).fetchone()[0]
        if count >= 10:
            raise HTTPException(status_code=400, detail="You can save up to 10 addresses.")
        make_default = payload.is_default or count == 0
        if make_default:
            conn.execute("UPDATE addresses SET is_default = 0 WHERE user_id = ?", (user["id"],))
        conn.execute(
            """INSERT INTO addresses (
                   id, user_id, label, recipient_name, address_line, city, state,
                   pincode, country, phone, is_default, created_at, updated_at
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                address_id, user["id"], payload.label.strip(), payload.recipient_name.strip(),
                payload.address_line.strip(), payload.city.strip(), payload.state.strip(),
                payload.pincode.strip(), payload.country.strip(), payload.phone.strip(),
                1 if make_default else 0, now, now,
            ),
        )
    return {"ok": True, "address_id": address_id, "is_default": make_default}


@router.put("/addresses/{address_id}")
def update_address(
    address_id: str,
    payload: AddressRequest,
    user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    now = _now_iso()
    with get_conn() as conn:
        existing = conn.execute(
            "SELECT id FROM addresses WHERE id = ? AND user_id = ?", (address_id, user["id"])
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Address not found.")
        if payload.is_default:
            conn.execute("UPDATE addresses SET is_default = 0 WHERE user_id = ?", (user["id"],))
        conn.execute(
            """UPDATE addresses SET label = ?, recipient_name = ?, address_line = ?, city = ?,
                   state = ?, pincode = ?, country = ?, phone = ?, is_default = ?, updated_at = ?
               WHERE id = ? AND user_id = ?""",
            (
                payload.label.strip(), payload.recipient_name.strip(), payload.address_line.strip(),
                payload.city.strip(), payload.state.strip(), payload.pincode.strip(),
                payload.country.strip(), payload.phone.strip(), 1 if payload.is_default else 0,
                now, address_id, user["id"],
            ),
        )
    return {"ok": True, "address_id": address_id}


@router.delete("/addresses/{address_id}")
def delete_address(address_id: str, user: dict = Depends(get_current_user)) -> dict[str, Any]:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM addresses WHERE id = ? AND user_id = ?", (address_id, user["id"]))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Address not found.")
        remaining = conn.execute(
            "SELECT id FROM addresses WHERE user_id = ? ORDER BY updated_at DESC LIMIT 1", (user["id"],)
        ).fetchone()
        if remaining:
            conn.execute("UPDATE addresses SET is_default = 1 WHERE id = ?", (remaining["id"],))
    return {"ok": True}


# --- Wishlist ---

@router.get("/wishlist")
def get_wishlist(user: dict = Depends(get_current_user)) -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT p.* FROM wishlist w
               JOIN products p ON p.id = w.product_id
               WHERE w.user_id = ?
               ORDER BY w.created_at DESC""",
            (user["id"],),
        ).fetchall()
    return {"items": [serialize_product(r) for r in rows]}


@router.post("/wishlist/{product_id}")
def toggle_wishlist(product_id: str, user: dict = Depends(get_current_user)) -> dict[str, Any]:
    with get_conn() as conn:
        prod = conn.execute(
            "SELECT id FROM products WHERE id = ? AND (owner_user_id IS NULL OR owner_user_id = ?)",
            (product_id, user["id"]),
        ).fetchone()
        if not prod:
            raise HTTPException(status_code=404, detail="Product not found.")
        exists = conn.execute(
            "SELECT 1 FROM wishlist WHERE user_id = ? AND product_id = ?",
            (user["id"], product_id),
        ).fetchone()
        if exists:
            conn.execute(
                "DELETE FROM wishlist WHERE user_id = ? AND product_id = ?",
                (user["id"], product_id),
            )
            return {"saved": False, "product_id": product_id}
        conn.execute(
            "INSERT INTO wishlist (user_id, product_id, created_at) VALUES (?, ?, ?)",
            (user["id"], product_id, _now_iso()),
        )
        return {"saved": True, "product_id": product_id}


# --- Cart ---

@router.get("/cart")
def get_cart(user: dict = Depends(get_current_user)) -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT c.id AS cart_item_id, c.variant_id, c.selected_size, c.selected_colour, c.quantity, p.*
               FROM cart_items c
               JOIN products p ON p.id = c.product_id
               WHERE c.user_id = ?
               ORDER BY c.created_at DESC""",
            (user["id"],),
        ).fetchall()

    items = []
    subtotal = 0.0
    for r in rows:
        prod = serialize_product(r)
        unit_price = prod["discounted_price_amount"] if prod["discounted_price_amount"] is not None else (prod["price_amount"] or 0.0)
        line_total = round(unit_price * r["quantity"], 2)
        subtotal += line_total
        items.append(
            {
                "cart_item_id": r["cart_item_id"],
                "variant_id": r["variant_id"],
                "selected_size": r["selected_size"],
                "selected_colour": r["selected_colour"],
                "quantity": r["quantity"],
                "unit_price_inr": unit_price,
                "line_total_inr": line_total,
                "product": prod,
            }
        )
    return {
        "items": items,
        "subtotal_inr": round(subtotal, 2),
        "currency": "INR",
        "notice": "Payment is processed only when Razorpay test credentials are configured.",
    }


@router.post("/cart")
def add_to_cart(payload: CartAddRequest, user: dict = Depends(get_current_user)) -> dict[str, Any]:
    with get_conn() as conn:
        prod = conn.execute(
            """SELECT id, title, stock_qty, is_sample_data FROM products
               WHERE id = ? AND (owner_user_id IS NULL OR owner_user_id = ?)""",
            (payload.product_id, user["id"]),
        ).fetchone()
        if not prod:
            raise HTTPException(status_code=404, detail="Product not found.")
        if prod["is_sample_data"]:
            raise HTTPException(status_code=409, detail="Catalog sample items cannot be purchased.")
        existing = conn.execute(
            """SELECT id, quantity FROM cart_items
               WHERE user_id = ? AND product_id = ? AND COALESCE(selected_size,'') = COALESCE(?,'')""",
            (user["id"], payload.product_id, payload.selected_size),
        ).fetchone()
        if existing:
            if existing["quantity"] + payload.quantity > prod["stock_qty"]:
                raise HTTPException(status_code=409, detail="Requested quantity is greater than available stock.")
            conn.execute(
                "UPDATE cart_items SET quantity = ? WHERE id = ?",
                (min(existing["quantity"] + payload.quantity, 20), existing["id"]),
            )
            return {"ok": True, "cart_item_id": existing["id"]}
        if prod["stock_qty"] < payload.quantity:
            raise HTTPException(status_code=409, detail="This product is currently out of stock.")
        cid = str(uuid.uuid4())
        conn.execute(
            """INSERT INTO cart_items (id, user_id, product_id, selected_size, selected_colour, quantity, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (cid, user["id"], payload.product_id, payload.selected_size, payload.selected_colour, payload.quantity, _now_iso()),
        )
        return {"ok": True, "cart_item_id": cid}


@router.patch("/cart/{cart_item_id}")
def update_cart_item(
    cart_item_id: str, payload: CartUpdateRequest, user: dict = Depends(get_current_user)
) -> dict[str, Any]:
    with get_conn() as conn:
        available = conn.execute(
            """SELECT c.variant_id, p.stock_qty, p.is_sample_data,
                      COALESCE(v.stock_qty, p.stock_qty) AS available_qty
               FROM cart_items c JOIN products p ON p.id = c.product_id
               LEFT JOIN product_variants v ON v.id = c.variant_id
               WHERE c.id = ? AND c.user_id = ?""",
            (cart_item_id, user["id"]),
        ).fetchone()
        if not available:
            raise HTTPException(status_code=404, detail="Cart item not found.")
        if available["is_sample_data"] or available["available_qty"] < payload.quantity:
            raise HTTPException(status_code=409, detail="Requested quantity is greater than available stock.")
        cur = conn.execute(
            "UPDATE cart_items SET quantity = ? WHERE id = ? AND user_id = ?",
            (payload.quantity, cart_item_id, user["id"]),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Cart item not found.")
    return {"ok": True}


@router.delete("/cart/{cart_item_id}")
def remove_cart_item(cart_item_id: str, user: dict = Depends(get_current_user)) -> dict[str, Any]:
    with get_conn() as conn:
        conn.execute("DELETE FROM cart_items WHERE id = ? AND user_id = ?", (cart_item_id, user["id"]))
    return {"ok": True}


# --- Orders (Cash on Delivery ONLY) ---

class CodCheckoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    address_id: str = Field(min_length=1, max_length=80)
    coupon_code: str | None = Field(default=None, max_length=40)
    idempotency_key: str = Field(min_length=10, max_length=100, pattern=r"^[a-zA-Z0-9_-]+$")


@router.post("/orders/cod-checkout", status_code=201)
def cod_checkout(payload: CodCheckoutRequest, user: dict = Depends(get_current_user)) -> dict[str, Any]:
    """Create a real Cash-on-Delivery order with atomic stock reservation & PENDING payment status."""
    settings = get_settings()
    if not settings.cod_enabled:
        raise HTTPException(status_code=503, detail="Cash on Delivery checkout is currently disabled.")
    import hashlib
    idem_hash = hashlib.sha256(f"cod:{user['id']}:{payload.idempotency_key}".encode()).hexdigest()
    now = _now_iso()

    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute(
            "SELECT id, status, payment_status, total_inr FROM orders WHERE idempotency_key = ? AND user_id = ?",
            (idem_hash, user["id"]),
        ).fetchone()
        if existing:
            return {
                "ok": True,
                "order_id": existing["id"],
                "status": existing["status"],
                "payment_mode": "cod",
                "payment_status": existing["payment_status"],
                "total_inr": existing["total_inr"],
                "duplicate": True,
            }

        address = conn.execute(
            "SELECT * FROM addresses WHERE id = ? AND user_id = ?",
            (payload.address_id, user["id"]),
        ).fetchone()
        if not address:
            raise HTTPException(status_code=404, detail="Selected delivery address not found.")

        rows = conn.execute(
            """SELECT c.id AS cart_item_id, c.product_id, c.variant_id, c.selected_size,
                      c.selected_colour, c.quantity, p.title, p.price_amount,
                      p.discounted_price_amount, p.stock_qty, p.is_sample_data
               FROM cart_items c JOIN products p ON p.id = c.product_id
               WHERE c.user_id = ?""",
            (user["id"],),
        ).fetchall()
        if not rows:
            raise HTTPException(status_code=400, detail="Your shopping cart is empty.")

        items: list[dict[str, Any]] = []
        subtotal = 0.0
        for r in rows:
            if r["is_sample_data"]:
                raise HTTPException(status_code=409, detail=f"{r['title']} is a catalog sample and cannot be ordered.")
            unit_price = r["discounted_price_amount"] if r["discounted_price_amount"] is not None else r["price_amount"]
            if unit_price is None or unit_price <= 0:
                raise HTTPException(status_code=409, detail=f"{r['title']} has no valid price.")
            if r["stock_qty"] < r["quantity"]:
                raise HTTPException(status_code=409, detail=f"Insufficient stock for {r['title']}.")
            line_total = round(float(unit_price) * int(r["quantity"]), 2)
            subtotal += line_total
            items.append({
                "product_id": r["product_id"],
                "variant_id": r["variant_id"],
                "title": r["title"],
                "selected_size": r["selected_size"],
                "selected_colour": r["selected_colour"],
                "quantity": int(r["quantity"]),
                "unit_price_inr": float(unit_price),
                "line_total_inr": line_total,
            })

        discount = 0.0
        applied_coupon: str | None = None
        if payload.coupon_code and payload.coupon_code.strip():
            code = payload.coupon_code.strip().upper()
            cpn = conn.execute("SELECT * FROM coupons WHERE UPPER(code) = ?", (code,)).fetchone()
            if cpn and cpn["enabled"] and subtotal >= cpn["minimum_order_inr"]:
                if cpn["usage_limit"] is None or cpn["usage_count"] < cpn["usage_limit"]:
                    if cpn["discount_type"] == "percent":
                        discount = subtotal * (cpn["discount_value"] / 100.0)
                        if cpn["maximum_discount_inr"] is not None:
                            discount = min(discount, cpn["maximum_discount_inr"])
                    else:
                        discount = cpn["discount_value"]
                    discount = round(min(discount, subtotal), 2)
                    applied_coupon = code
                    conn.execute("UPDATE coupons SET usage_count = usage_count + 1 WHERE UPPER(code) = ?", (code,))

        final_total = round(max(0.0, subtotal - discount), 2)
        order_id = f"FV-{uuid.uuid4().hex[:10].upper()}"
        shipping = {k: address[k] for k in ("label", "recipient_name", "address_line", "city", "state", "pincode", "country", "phone")}

        conn.execute(
            """INSERT INTO orders
               (id, user_id, status, total_inr, items_snapshot_json, shipping_address_json,
                payment_mode, payment_status, shipping_method, tracking_code, created_at,
                address_id, idempotency_key, coupon_code, discount_inr)
               VALUES (?, ?, 'confirmed', ?, ?, ?, 'cod', 'PENDING', 'standard_cod', ?, ?, ?, ?, ?, ?)""",
            (
                order_id, user["id"], final_total, json.dumps(items), json.dumps(shipping),
                f"COD-{order_id[-6:]}", now, payload.address_id, idem_hash, applied_coupon, discount,
            ),
        )
        for item in items:
            upd = conn.execute(
                "UPDATE products SET stock_qty = stock_qty - ? WHERE id = ? AND is_sample_data = 0 AND stock_qty >= ?",
                (item["quantity"], item["product_id"], item["quantity"]),
            )
            if upd.rowcount != 1:
                raise HTTPException(status_code=409, detail=f"Stock changed for {item['title']}. Please retry.")
            conn.execute(
                """INSERT INTO order_items
                   (id, order_id, product_id, variant_id, title_snapshot, selected_size,
                    selected_colour, quantity, unit_price_inr, line_total_inr)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    str(uuid.uuid4()), order_id, item["product_id"], item["variant_id"], item["title"],
                    item["selected_size"], item["selected_colour"], item["quantity"], item["unit_price_inr"], item["line_total_inr"],
                ),
            )
            conn.execute(
                """INSERT INTO inventory_movements
                   (id, product_id, variant_id, quantity_delta, reason, actor_user_id, order_id, created_at)
                   VALUES (?, ?, ?, ?, 'cod_order_stock_reserved', ?, ?, ?)""",
                (str(uuid.uuid4()), item["product_id"], item["variant_id"], -item["quantity"], user["id"], order_id, now),
            )

        conn.execute("DELETE FROM cart_items WHERE user_id = ?", (user["id"],))
        conn.execute(
            """INSERT INTO notifications (id, user_id, channel, title, body, is_read, created_at)
               VALUES (?, ?, 'in_app', ?, ?, 0, ?)""",
            (
                str(uuid.uuid4()), user["id"], f"COD Order Confirmed — {order_id}",
                f"Total payable on delivery: ₹{final_total:,.0f} (Payment status: PENDING until cash is collected).", now,
            ),
        )
    return {
        "ok": True,
        "order_id": order_id,
        "status": "confirmed",
        "payment_mode": "cod",
        "payment_status": "PENDING",
        "subtotal_inr": round(subtotal, 2),
        "discount_inr": discount,
        "coupon_code": applied_coupon,
        "total_inr": final_total,
        "tracking_code": f"COD-{order_id[-6:]}",
        "duplicate": False,
    }


@router.post("/orders/checkout", include_in_schema=False)
def legacy_sandbox_checkout(user: dict = Depends(get_current_user)) -> dict[str, Any]:
    raise HTTPException(status_code=410, detail="Use /api/v1/orders/cod-checkout for Cash on Delivery orders.")


class ReturnOrCancelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=300)


class TestDispatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    channel: ChannelType
    recipient: str = Field(min_length=3, max_length=160)
    title: str = Field(default="FASHIONVERSE AI Notification", max_length=120)
    body: str = Field(default="Consent-verified test notification.", max_length=500)


@router.get("/orders")
def list_orders(user: dict = Depends(get_current_user)) -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC", (user["id"],)
        ).fetchall()
        ret_rows = conn.execute(
            "SELECT order_id, action_type, reason, status, created_at FROM returns WHERE user_id = ?",
            (user["id"],),
        ).fetchall()
    ret_map: dict[str, list[dict[str, Any]]] = {}
    for rr in ret_rows:
        ret_map.setdefault(rr["order_id"], []).append(dict(rr))
    return {
        "items": [
            {
                "id": r["id"],
                "status": r["status"],
                "total_inr": r["total_inr"],
                "items": json.loads(r["items_snapshot_json"]),
                "shipping_address": json.loads(r["shipping_address_json"]),
                "payment_mode": r["payment_mode"],
                "payment_status": r["payment_status"],
                "shipping_method": r["shipping_method"],
                "tracking_code": r["tracking_code"],
                "returns": ret_map.get(r["id"], []),
                "created_at": r["created_at"],
            }
            for r in rows
        ]
    }


@router.post("/orders/{order_id}/cancel")
def cancel_order(order_id: str, payload: ReturnOrCancelRequest, user: dict = Depends(get_current_user)) -> dict[str, Any]:
    now = _now_iso()
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id, status, payment_status FROM orders WHERE id = ? AND user_id = ?", (order_id, user["id"])
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Order not found.")
        if row["status"] in ("cancelled", "delivered"):
            raise HTTPException(status_code=400, detail=f"Order in status '{row['status']}' cannot be cancelled.")
        if row["payment_status"] == "COLLECTED":
            raise HTTPException(status_code=409, detail="Cash has already been collected for this order; request a return instead.")
        if row["payment_status"] == "pending":
            raise HTTPException(status_code=409, detail="Payment is still pending. Wait for the payment result before cancelling.")
        if row["payment_status"] == "paid":
            conn.execute("UPDATE orders SET status = 'cancellation_requested' WHERE id = ?", (order_id,))
            result_status = "requested"
        else:
            conn.execute("UPDATE orders SET status = 'cancelled', payment_status = 'CANCELLED' WHERE id = ?", (order_id,))
            items = conn.execute("SELECT product_id, quantity FROM order_items WHERE order_id = ?", (order_id,)).fetchall()
            for it in items:
                conn.execute("UPDATE products SET stock_qty = stock_qty + ? WHERE id = ?", (it["quantity"], it["product_id"]))
                conn.execute(
                    """INSERT INTO inventory_movements
                       (id, product_id, variant_id, quantity_delta, reason, actor_user_id, order_id, created_at)
                       VALUES (?, ?, NULL, ?, 'order_cancelled_stock_restored', ?, ?, ?)""",
                    (str(uuid.uuid4()), it["product_id"], it["quantity"], user["id"], order_id, now),
                )
            result_status = "completed"
        conn.execute(
            """INSERT INTO returns (id, order_id, user_id, action_type, reason, status, created_at)
               VALUES (?, ?, ?, 'cancel', ?, ?, ?)""",
            (str(uuid.uuid4()), order_id, user["id"], payload.reason.strip(), result_status, now),
        )
        conn.execute(
            """INSERT INTO notifications (id, user_id, channel, title, body, is_read, created_at)
               VALUES (?, ?, 'in_app', ?, ?, 0, ?)""",
            (str(uuid.uuid4()), user["id"], f"Order Cancelled — {order_id}", f"Reason: {payload.reason.strip()}", now),
        )
    return {"ok": True, "order_id": order_id, "status": result_status}


@router.post("/orders/{order_id}/return")
def request_return(order_id: str, payload: ReturnOrCancelRequest, user: dict = Depends(get_current_user)) -> dict[str, Any]:
    now = _now_iso()
    with get_conn() as conn:
        row = conn.execute("SELECT id, status FROM orders WHERE id = ? AND user_id = ?", (order_id, user["id"])).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Order not found.")
        if row["status"] == "cancelled":
            raise HTTPException(status_code=400, detail="Cancelled orders are not eligible for return.")
        rid = str(uuid.uuid4())
        conn.execute(
            """INSERT INTO returns (id, order_id, user_id, action_type, reason, status, created_at)
               VALUES (?, ?, ?, 'return', ?, 'requested', ?)""",
            (rid, order_id, user["id"], payload.reason.strip(), now),
        )
        conn.execute(
            """INSERT INTO notifications (id, user_id, channel, title, body, is_read, created_at)
               VALUES (?, ?, 'in_app', ?, ?, 0, ?)""",
            (str(uuid.uuid4()), user["id"], f"Return Requested — {order_id}", f"Reason: {payload.reason.strip()}", now),
        )
    return {"ok": True, "return_id": rid, "order_id": order_id, "status": "requested"}


@router.post("/notifications/test-dispatch")
async def test_notification_dispatch(payload: TestDispatchRequest, user: dict = Depends(get_current_user)) -> dict[str, Any]:
    with get_conn() as conn:
        consent = conn.execute(
            """SELECT granted FROM user_consent_records
               WHERE user_id = ? AND consent_type = 'notifications'
               ORDER BY recorded_at DESC LIMIT 1""",
            (user["id"],),
        ).fetchone()
    consented = bool(consent and consent["granted"])
    res = await dispatch_notification(payload.channel, payload.recipient, payload.title, payload.body, user_consented=consented)
    return {
        "channel": res.channel,
        "sent": res.sent,
        "mode": res.mode,
        "detail": res.detail,
        "user_consented": consented,
    }


# --- Notifications ---

@router.get("/notifications")
def list_notifications(user: dict = Depends(get_current_user)) -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM notifications WHERE user_id = ? ORDER BY created_at DESC LIMIT 30",
            (user["id"],),
        ).fetchall()
    return {
        "items": [
            {
                "id": r["id"],
                "channel": r["channel"],
                "title": r["title"],
                "body": r["body"],
                "is_read": bool(r["is_read"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]
    }


@router.post("/notifications/{notif_id}/read")
def mark_notification_read(notif_id: str, user: dict = Depends(get_current_user)) -> dict[str, Any]:
    with get_conn() as conn:
        conn.execute(
            "UPDATE notifications SET is_read = 1 WHERE id = ? AND user_id = ?",
            (notif_id, user["id"]),
        )
    return {"ok": True}


# --- Recently Viewed Products ---

@router.get("/recently-viewed")
def get_recently_viewed(user: dict = Depends(get_current_user)) -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT p.* FROM recently_viewed_products rv
               JOIN products p ON p.id = rv.product_id
               WHERE rv.user_id = ?
               ORDER BY rv.viewed_at DESC LIMIT 8""",
            (user["id"],),
        ).fetchall()
    return {"items": [serialize_product(r) for r in rows]}


@router.post("/recently-viewed/{product_id}")
def record_recently_viewed(product_id: str, user: dict = Depends(get_current_user)) -> dict[str, Any]:
    with get_conn() as conn:
        prod = conn.execute("SELECT id FROM products WHERE id = ?", (product_id,)).fetchone()
        if not prod:
            raise HTTPException(status_code=404, detail="Product not found.")
        conn.execute(
            """INSERT INTO recently_viewed_products (user_id, product_id, viewed_at)
               VALUES (?, ?, ?)
               ON CONFLICT(user_id, product_id) DO UPDATE SET viewed_at = excluded.viewed_at""",
            (user["id"], product_id, _now_iso()),
        )
    return {"ok": True}


# --- Coupon Validation (server-side calculation) ---

class CouponValidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=2, max_length=40)
    subtotal_inr: float = Field(ge=0)


@router.post("/coupons/validate")
def validate_coupon(payload: CouponValidateRequest) -> dict[str, Any]:
    code = payload.code.strip().upper()
    now_iso = _now_iso()
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM coupons WHERE UPPER(code) = ?", (code,)).fetchone()
    if not row or not row["enabled"]:
        raise HTTPException(status_code=404, detail="Coupon code is invalid or inactive.")
    if row["starts_at"] and row["starts_at"] > now_iso:
        raise HTTPException(status_code=400, detail="Coupon is not active yet.")
    if row["expires_at"] and row["expires_at"] < now_iso:
        raise HTTPException(status_code=400, detail="Coupon has expired.")
    if row["usage_limit"] is not None and row["usage_count"] >= row["usage_limit"]:
        raise HTTPException(status_code=400, detail="Coupon usage limit has been reached.")
    if payload.subtotal_inr < row["minimum_order_inr"]:
        raise HTTPException(
            status_code=400,
            detail=f"Minimum order ₹{row['minimum_order_inr']:,.0f} required for coupon {code}.",
        )
    if row["discount_type"] == "percent":
        discount = payload.subtotal_inr * (row["discount_value"] / 100.0)
        if row["maximum_discount_inr"] is not None:
            discount = min(discount, row["maximum_discount_inr"])
    else:
        discount = row["discount_value"]
    discount = round(min(discount, payload.subtotal_inr), 2)
    return {
        "valid": True,
        "code": code,
        "discount_type": row["discount_type"],
        "discount_inr": discount,
        "final_total_inr": round(payload.subtotal_inr - discount, 2),
    }


@router.get("/payments/status")
def public_payment_status() -> dict[str, Any]:
    """Non-secret payment configuration status for checkout UI honesty."""
    settings = get_settings()
    return {
        "payment_mode": "cod_only",
        "cod_enabled": bool(settings.cod_enabled),
        "online_payments_enabled": False,
        "razorpay_mode": "disabled",
        "razorpay_test_configured": False,
        "live_payments_enabled": False,
        "notice": "Cash on Delivery ONLY. Payment status remains PENDING until actual cash is collected.",
    }
