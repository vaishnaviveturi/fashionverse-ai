"""Multi-vendor seller registration, approval, product management & order ledger endpoints."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.config import get_settings
from app.core.security import get_current_user, require_role
from app.db.database import get_conn

router = APIRouter(tags=["Multi-Vendor Marketplace"])
admin_only = require_role("admin", "super_admin")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class SellerRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    store_name: str = Field(min_length=2, max_length=120)
    business_email: EmailStr
    phone: str = Field(min_length=7, max_length=20, pattern=r"^[+0-9 ()-]+$")
    gst_or_tax_id: str = Field(default="", max_length=40)
    payout_upi_or_bank: str = Field(default="", max_length=120)


class SellerStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str = Field(pattern="^(pending|approved|rejected|suspended)$")
    commission_pct: float | None = Field(default=None, ge=0.0, le=50.0)


class SellerProductCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=2, max_length=240)
    brand: str = Field(min_length=1, max_length=120)
    sku: str = Field(default="", max_length=80)
    category: str = Field(default="tops", max_length=60)
    subcategory: str = Field(default="", max_length=80)
    gender: str = Field(default="unisex", pattern="^(women|men|unisex|kids_boys|kids_girls)$")
    description: str = Field(default="", max_length=2000)
    price_amount: float = Field(gt=0)
    stock_qty: int = Field(ge=0, le=100000)
    image_url: str = Field(default="", max_length=500)
    materials: list[str] = Field(default_factory=list)
    colours: list[str] = Field(default_factory=lambda: ["Cream"])
    sizes: list[str] = Field(default_factory=lambda: ["S", "M", "L"])
    occasions: list[str] = Field(default_factory=list)
    styles: list[str] = Field(default_factory=list)
    swatch_hex: str = Field(default="#6B705C", pattern=r"^#[0-9A-Fa-f]{6}$")


class SellerStockUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stock_qty: int = Field(ge=0, le=100000)


def _require_approved_seller(user: dict[str, Any]) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM sellers WHERE user_id = ?", (user["id"],)).fetchone()
    if not row:
        raise HTTPException(status_code=403, detail="Register a seller account first.")
    if row["status"] != "approved":
        raise HTTPException(status_code=403, detail=f"Seller account status is '{row['status']}'. Admin approval required.")
    return dict(row)


@router.post("/sellers/register", status_code=201)
def register_seller(payload: SellerRegisterRequest, user: dict = Depends(get_current_user)) -> dict[str, Any]:
    settings = get_settings()
    now = _now_iso()
    with get_conn() as conn:
        existing = conn.execute("SELECT id, status FROM sellers WHERE user_id = ?", (user["id"],)).fetchone()
        if existing:
            return {"ok": True, "seller_id": existing["id"], "status": existing["status"], "message": "Seller application already exists."}
        seller_id = f"sel-{uuid.uuid4().hex[:10]}"
        conn.execute(
            """INSERT INTO sellers
               (id, user_id, store_name, business_email, phone, gst_or_tax_id, status, commission_pct, payout_upi_or_bank, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?, ?)""",
            (
                seller_id,
                user["id"],
                payload.store_name.strip(),
                payload.business_email.lower().strip(),
                payload.phone.strip(),
                payload.gst_or_tax_id.strip(),
                settings.platform_commission_pct,
                payload.payout_upi_or_bank.strip(),
                now,
                now,
            ),
        )
        conn.execute(
            """INSERT INTO audit_logs (id, actor_user_id, action, resource, details_json, created_at)
               VALUES (?, ?, 'seller_registered', 'sellers', ?, ?)""",
            (str(uuid.uuid4()), user["id"], json.dumps({"seller_id": seller_id, "store_name": payload.store_name.strip()}), now),
        )
    return {"ok": True, "seller_id": seller_id, "status": "pending", "message": "Seller application submitted for admin approval."}


@router.get("/sellers/me")
def get_my_seller_profile(user: dict = Depends(get_current_user)) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM sellers WHERE user_id = ?", (user["id"],)).fetchone()
        if not row:
            return {"registered": False, "seller": None}
        seller = dict(row)
        prod_count = conn.execute("SELECT COUNT(*) FROM products WHERE seller_id = ?", (seller["id"],)).fetchone()[0]
        order_rows = conn.execute(
            """SELECT oi.order_id, oi.line_total_inr, o.status, o.payment_status
               FROM order_items oi
               JOIN products p ON p.id = oi.product_id
               JOIN orders o ON o.id = oi.order_id
               WHERE p.seller_id = ?""",
            (seller["id"],),
        ).fetchall()
    gross = sum(float(r["line_total_inr"]) for r in order_rows if r["status"] != "cancelled")
    collected = sum(float(r["line_total_inr"]) for r in order_rows if r["payment_status"] == "COLLECTED" and r["status"] != "cancelled")
    commission = round(collected * (float(seller["commission_pct"]) / 100.0), 2)
    return {
        "registered": True,
        "seller": seller,
        "metrics": {
            "products": prod_count,
            "order_lines": len(order_rows),
            "gross_sales_inr": round(gross, 2),
            "collected_sales_inr": round(collected, 2),
            "platform_commission_inr": commission,
            "net_payout_eligible_inr": round(collected - commission, 2),
        },
    }


@router.get("/sellers/products")
def list_seller_products(user: dict = Depends(get_current_user)) -> dict[str, Any]:
    seller = _require_approved_seller(user)
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM products WHERE seller_id = ? ORDER BY updated_at DESC",
            (seller["id"],),
        ).fetchall()
    return {
        "items": [
            {
                "id": r["id"],
                "title": r["title"],
                "brand": r["brand"],
                "sku": r["sku"],
                "category": r["category"],
                "gender": r["gender"],
                "price_amount": r["price_amount"],
                "stock_qty": r["stock_qty"],
                "verification_status": r["verification_status"],
                "images": json.loads(r["images_json"] or "[]"),
            }
            for r in rows
        ]
    }


@router.post("/sellers/products", status_code=201)
def create_seller_product(payload: SellerProductCreate, user: dict = Depends(get_current_user)) -> dict[str, Any]:
    seller = _require_approved_seller(user)
    pid = f"prod-{uuid.uuid4().hex[:10]}"
    now = _now_iso()
    images = [payload.image_url.strip()] if payload.image_url.strip().startswith("https://") else []
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO products (
                id, title, brand, sku, category, subcategory, gender, description,
                price_amount, discounted_price_amount, currency,
                images_json, colours_json, sizes_json, materials_json,
                occasions_json, styles_json, certifications_json,
                merchant, source_url, verification_status, is_sample_data,
                is_trending, is_new_arrival, rating, stock_qty, swatch_hex, accent_hex,
                provenance_json, extraction_status, seller_id, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, 'INR', ?, ?, ?, ?, ?, ?, '[]', ?, NULL, 'verified', 0, 0, 1, 0, ?, ?, '#E6E0D6', ?, 'seller_listed', ?, ?, ?)""",
            (
                pid,
                payload.title.strip(),
                payload.brand.strip(),
                payload.sku.strip() or f"SKU-{pid[-6:].upper()}",
                payload.category.strip(),
                payload.subcategory.strip(),
                payload.gender,
                payload.description.strip(),
                payload.price_amount,
                json.dumps(images),
                json.dumps(payload.colours),
                json.dumps(payload.sizes),
                json.dumps(payload.materials),
                json.dumps(payload.occasions),
                json.dumps(payload.styles),
                seller["store_name"],
                payload.stock_qty,
                payload.swatch_hex,
                json.dumps({"catalog": "seller_submission", "seller_id": seller["id"]}),
                seller["id"],
                now,
                now,
            ),
        )
    return {"ok": True, "product_id": pid}


@router.patch("/sellers/products/{product_id}/stock")
def update_seller_stock(product_id: str, payload: SellerStockUpdate, user: dict = Depends(get_current_user)) -> dict[str, Any]:
    seller = _require_approved_seller(user)
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE products SET stock_qty = ?, updated_at = ? WHERE id = ? AND seller_id = ?",
            (payload.stock_qty, _now_iso(), product_id, seller["id"]),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Seller product not found.")
    return {"ok": True, "product_id": product_id, "stock_qty": payload.stock_qty}


@router.delete("/sellers/products/{product_id}")
def delete_seller_product(product_id: str, user: dict = Depends(get_current_user)) -> dict[str, Any]:
    seller = _require_approved_seller(user)
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM products WHERE id = ? AND seller_id = ?", (product_id, seller["id"]))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Seller product not found.")
    return {"ok": True}


@router.get("/sellers/orders")
def list_seller_orders(user: dict = Depends(get_current_user)) -> dict[str, Any]:
    seller = _require_approved_seller(user)
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT oi.order_id, oi.title_snapshot, oi.selected_size, oi.quantity, oi.unit_price_inr, oi.line_total_inr,
                      o.status AS order_status, o.payment_mode, o.payment_status, o.created_at
               FROM order_items oi
               JOIN products p ON p.id = oi.product_id
               JOIN orders o ON o.id = oi.order_id
               WHERE p.seller_id = ?
               ORDER BY o.created_at DESC LIMIT 100""",
            (seller["id"],),
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.get("/admin/sellers")
def admin_list_sellers(admin: dict = Depends(admin_only)) -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT s.*, u.email AS user_email, u.full_name AS user_name
               FROM sellers s JOIN users u ON u.id = s.user_id
               ORDER BY s.created_at DESC"""
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.patch("/admin/sellers/{seller_id}/status")
def admin_update_seller_status(seller_id: str, payload: SellerStatusUpdate, admin: dict = Depends(admin_only)) -> dict[str, Any]:
    now = _now_iso()
    with get_conn() as conn:
        row = conn.execute("SELECT user_id, store_name FROM sellers WHERE id = ?", (seller_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Seller not found.")
        if payload.commission_pct is not None:
            conn.execute(
                "UPDATE sellers SET status = ?, commission_pct = ?, updated_at = ? WHERE id = ?",
                (payload.status, payload.commission_pct, now, seller_id),
            )
        else:
            conn.execute(
                "UPDATE sellers SET status = ?, updated_at = ? WHERE id = ?",
                (payload.status, now, seller_id),
            )
        if payload.status == "approved":
            conn.execute("UPDATE users SET role = 'seller' WHERE id = ? AND role = 'customer'", (row["user_id"],))
        conn.execute(
            """INSERT INTO notifications (id, user_id, channel, title, body, is_read, created_at)
               VALUES (?, ?, 'in_app', ?, ?, 0, ?)""",
            (str(uuid.uuid4()), row["user_id"], f"Seller Status: {payload.status.title()}", f"Store '{row['store_name']}' is now {payload.status}.", now),
        )
        conn.execute(
            """INSERT INTO audit_logs (id, actor_user_id, action, resource, details_json, created_at)
               VALUES (?, ?, 'seller_status_updated', 'sellers', ?, ?)""",
            (str(uuid.uuid4()), admin["id"], json.dumps({"seller_id": seller_id, "status": payload.status}), now),
        )
    return {"ok": True, "seller_id": seller_id, "status": payload.status}
