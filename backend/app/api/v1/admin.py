"""RBAC-protected Admin Dashboard endpoints."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import get_settings
from app.core.security import require_role
from app.db.database import get_conn

router = APIRouter(prefix="/admin", tags=["Admin Dashboard"])
admin_only = require_role("admin", "super_admin")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class CategoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str = Field(min_length=2, max_length=60, pattern=r"^[a-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=100)


class SubcategoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str = Field(min_length=2, max_length=60, pattern=r"^[a-z0-9_-]+$")
    category_slug: str = Field(min_length=2, max_length=60)
    name: str = Field(min_length=2, max_length=120)
    audience: str = Field(pattern="^(women|men|unisex|kids_boys|kids_girls)$")


class AdminProductCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=2, max_length=240)
    brand: str = Field(min_length=1, max_length=120)
    category: str = Field(default="tops")
    gender: str = Field(default="unisex")
    description: str = Field(default="")
    price_amount: float = Field(gt=0)
    stock_qty: int = Field(default=0, ge=0, le=100000)
    materials: list[str] = Field(default_factory=list)
    colours: list[str] = Field(default_factory=lambda: ["Cream"])
    sizes: list[str] = Field(default_factory=lambda: ["S", "M", "L"])
    swatch_hex: str = Field(default="#6B705C", pattern=r"^#[0-9A-Fa-f]{6}$")


class RoleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: str = Field(pattern="^(customer|seller|admin|auditor|super_admin)$")


@router.get("/overview")
def admin_overview(admin: dict = Depends(admin_only)) -> dict[str, Any]:
    settings = get_settings()
    with get_conn() as conn:
        stats = {
            "users": conn.execute("SELECT COUNT(*) FROM users").fetchone()[0],
            "products": conn.execute("SELECT COUNT(*) FROM products").fetchone()[0],
            "orders": conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0],
            "extractions_total": conn.execute("SELECT COUNT(*) FROM product_extraction_records").fetchone()[0],
            "extractions_failed": conn.execute(
                "SELECT COUNT(*) FROM product_extraction_records WHERE status = 'failed'"
            ).fetchone()[0],
            "generated_outfits": conn.execute("SELECT COUNT(*) FROM generated_outfits").fetchone()[0],
            "sustainability_reports": conn.execute("SELECT COUNT(*) FROM sustainability_reports").fetchone()[0],
            "rag_sources": conn.execute("SELECT COUNT(*) FROM rag_sources").fetchone()[0],
            "audit_logs": conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0],
            "reviews": conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0],
            "background_jobs": conn.execute("SELECT COUNT(*) FROM background_jobs").fetchone()[0],
        }
    return {
        "stats": stats,
        "integrations": settings.integration_status,
        "database_mode": settings.database_mode,
        "notification_adapters": [
            {"channel": "whatsapp", "configured": settings.integration_status["whatsapp"]},
            {"channel": "gmail", "configured": settings.integration_status["gmail"]},
            {"channel": "ms_graph", "configured": settings.integration_status["ms_graph"]},
            {"channel": "telegram", "configured": settings.integration_status["telegram"]},
        ],
    }


@router.get("/users")
def list_users(admin: dict = Depends(admin_only)) -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, full_name, email, role, created_at FROM users ORDER BY created_at DESC"
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.patch("/users/{user_id}/role")
def update_user_role(user_id: str, payload: RoleUpdate, admin: dict = Depends(admin_only)) -> dict[str, Any]:
    with get_conn() as conn:
        target = conn.execute("SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="User not found.")
        privileged_roles = {"admin", "super_admin"}
        if admin["role"] != "super_admin" and (
            payload.role in privileged_roles or target["role"] in privileged_roles
        ):
            raise HTTPException(status_code=403, detail="Only a super admin can change administrator roles.")
        if admin["id"] == user_id and payload.role != admin["role"]:
            raise HTTPException(status_code=400, detail="You cannot change your own role.")
        cur = conn.execute("UPDATE users SET role = ? WHERE id = ?", (payload.role, user_id))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="User not found.")
        conn.execute(
            """INSERT INTO audit_logs (id, actor_user_id, action, resource, details_json, created_at)
               VALUES (?, ?, 'role_updated', 'users', ?, ?)""",
            (str(uuid.uuid4()), admin["id"], json.dumps({"target_user": user_id, "role": payload.role}), _now_iso()),
        )
    return {"ok": True}


@router.post("/products")
def admin_create_product(payload: AdminProductCreate, admin: dict = Depends(admin_only)) -> dict[str, Any]:
    pid = f"adm-{uuid.uuid4().hex[:8]}"
    now = _now_iso()
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO products (
                id, title, brand, category, gender, description,
                price_amount, discounted_price_amount, currency,
                images_json, colours_json, sizes_json, materials_json,
                occasions_json, styles_json, certifications_json,
                merchant, source_url, verification_status, is_sample_data,
                is_trending, is_new_arrival, rating, stock_qty, swatch_hex, accent_hex,
                provenance_json, extraction_status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, 'INR', '[]', ?, ?, ?, '["casual"]', '["minimalist"]', '[]', 'Admin Catalog', NULL, 'manual_entry', 0, 0, 1, 0, ?, ?, '#E6E0D6', '{"all":"admin_entry"}', 'manual', ?, ?)""",
            (
                pid,
                payload.title,
                payload.brand,
                payload.category,
                payload.gender,
                payload.description,
                payload.price_amount,
                json.dumps(payload.colours),
                json.dumps(payload.sizes),
                json.dumps(payload.materials),
                payload.swatch_hex,
                payload.stock_qty,
                now,
                now,
            ),
        )
        conn.execute(
            """INSERT INTO audit_logs (id, actor_user_id, action, resource, details_json, created_at)
               VALUES (?, ?, 'product_created', 'products', ?, ?)""",
            (str(uuid.uuid4()), admin["id"], json.dumps({"product_id": pid, "title": payload.title}), now),
        )
    return {"ok": True, "product_id": pid}


@router.delete("/products/{product_id}")
def admin_delete_product(product_id: str, admin: dict = Depends(admin_only)) -> dict[str, Any]:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM products WHERE id = ?", (product_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Product not found.")
        conn.execute(
            """INSERT INTO audit_logs (id, actor_user_id, action, resource, details_json, created_at)
               VALUES (?, ?, 'product_deleted', 'products', ?, ?)""",
            (str(uuid.uuid4()), admin["id"], json.dumps({"product_id": product_id}), _now_iso()),
        )
    return {"ok": True}


@router.get("/extractions")
def admin_extractions(admin: dict = Depends(admin_only)) -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM product_extraction_records ORDER BY created_at DESC LIMIT 50"
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.get("/orders")
def admin_orders(admin: dict = Depends(admin_only)) -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM orders ORDER BY created_at DESC LIMIT 50").fetchall()
    return {
        "items": [
            {
                "id": r["id"],
                "user_id": r["user_id"],
                "status": r["status"],
                "total_inr": r["total_inr"],
                "payment_mode": r["payment_mode"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]
    }


@router.get("/audit-logs")
def admin_audit_logs(admin: dict = Depends(admin_only)) -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM audit_logs ORDER BY created_at DESC LIMIT 100"
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.post("/categories")
def admin_create_category(payload: CategoryCreate, admin: dict = Depends(admin_only)) -> dict[str, Any]:
    with get_conn() as conn:
        conn.execute("INSERT OR IGNORE INTO categories (slug, name) VALUES (?, ?)", (payload.slug, payload.name))
    return {"ok": True, "slug": payload.slug}


@router.post("/subcategories")
def admin_create_subcategory(payload: SubcategoryCreate, admin: dict = Depends(admin_only)) -> dict[str, Any]:
    with get_conn() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO subcategories (slug, category_slug, name, audience) VALUES (?, ?, ?, ?)",
            (payload.slug, payload.category_slug, payload.name, payload.audience),
        )
    return {"ok": True, "slug": payload.slug}


@router.get("/jobs")
def admin_list_jobs(admin: dict = Depends(admin_only)) -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, job_type, status, error_message, created_at, updated_at FROM background_jobs ORDER BY created_at DESC LIMIT 50"
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


class StockUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stock_qty: int = Field(ge=0, le=100000)
    reason: str = Field(default="admin_stock_adjustment", min_length=2, max_length=120)


class OrderStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str = Field(pattern="^(pending_payment|confirmed|packed|shipped|delivered|cancelled)$")


class CouponCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=3, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    discount_type: str = Field(pattern="^(percent|fixed)$")
    discount_value: float = Field(gt=0)
    minimum_order_inr: float = Field(default=0, ge=0)
    maximum_discount_inr: float | None = Field(default=None, gt=0)
    usage_limit: int | None = Field(default=None, gt=0)


@router.patch("/products/{product_id}/stock")
def admin_update_stock(product_id: str, payload: StockUpdate, admin: dict = Depends(admin_only)) -> dict[str, Any]:
    now = _now_iso()
    with get_conn() as conn:
        row = conn.execute("SELECT stock_qty FROM products WHERE id = ?", (product_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Product not found.")
        product = conn.execute("SELECT is_sample_data FROM products WHERE id = ?", (product_id,)).fetchone()
        if product["is_sample_data"] and payload.stock_qty > 0:
            raise HTTPException(status_code=409, detail="Catalog samples cannot be offered as purchasable inventory.")
        delta = payload.stock_qty - int(row["stock_qty"])
        conn.execute("UPDATE products SET stock_qty = ?, updated_at = ? WHERE id = ?", (payload.stock_qty, now, product_id))
        conn.execute(
            """INSERT INTO inventory_movements (id, product_id, variant_id, quantity_delta, reason, actor_user_id, order_id, created_at)
               VALUES (?, ?, NULL, ?, ?, ?, NULL, ?)""",
            (str(uuid.uuid4()), product_id, delta, payload.reason, admin["id"], now),
        )
        conn.execute(
            """INSERT INTO audit_logs (id, actor_user_id, action, resource, details_json, created_at)
               VALUES (?, ?, 'stock_updated', 'products', ?, ?)""",
            (str(uuid.uuid4()), admin["id"], json.dumps({"product_id": product_id, "new_stock": payload.stock_qty, "delta": delta}), now),
        )
    return {"ok": True, "product_id": product_id, "stock_qty": payload.stock_qty, "delta": delta}


@router.patch("/orders/{order_id}/status")
def admin_update_order_status(order_id: str, payload: OrderStatusUpdate, admin: dict = Depends(admin_only)) -> dict[str, Any]:
    now = _now_iso()
    with get_conn() as conn:
        row = conn.execute("SELECT user_id, status, payment_mode, payment_status FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Order not found.")
        is_cod = str(row["payment_mode"]).lower() == "cod"
        if payload.status in {"confirmed", "packed", "shipped", "delivered"} and not is_cod and row["payment_status"] not in {"paid", "COLLECTED"}:
            raise HTTPException(status_code=409, detail="Fulfilment status requires a COD order or a confirmed paid order.")
        if payload.status == "cancelled" and row["payment_status"] in {"paid", "COLLECTED"}:
            raise HTTPException(status_code=409, detail="Refund collected funds before cancelling this order.")
        conn.execute("UPDATE orders SET status = ? WHERE id = ?", (payload.status, order_id))
        conn.execute(
            """INSERT INTO notifications (id, user_id, channel, title, body, is_read, created_at)
               VALUES (?, ?, 'in_app', ?, ?, 0, ?)""",
            (str(uuid.uuid4()), row["user_id"], f"Order {order_id} — {payload.status.replace('_', ' ').title()}", f"Order status updated to {payload.status}.", now),
        )
        conn.execute(
            """INSERT INTO audit_logs (id, actor_user_id, action, resource, details_json, created_at)
               VALUES (?, ?, 'order_status_updated', 'orders', ?, ?)""",
            (str(uuid.uuid4()), admin["id"], json.dumps({"order_id": order_id, "from": row["status"], "to": payload.status}), now),
        )
    return {"ok": True, "order_id": order_id, "status": payload.status}


@router.post("/orders/{order_id}/cod-collected")
def admin_mark_cod_collected(order_id: str, admin: dict = Depends(admin_only)) -> dict[str, Any]:
    """Mark a Cash-on-Delivery order as COLLECTED only after actual cash collection."""
    now = _now_iso()
    with get_conn() as conn:
        row = conn.execute("SELECT user_id, payment_mode, payment_status, status, total_inr FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Order not found.")
        if str(row["payment_mode"]).lower() != "cod":
            raise HTTPException(status_code=400, detail="Only Cash-on-Delivery orders can be marked cash collected.")
        if row["status"] == "cancelled":
            raise HTTPException(status_code=409, detail="Cancelled orders cannot be marked cash collected.")
        conn.execute(
            "UPDATE orders SET payment_status = 'COLLECTED', status = 'delivered', cod_collected_at = ?, cod_collected_by = ? WHERE id = ?",
            (now, admin["id"], order_id),
        )
        conn.execute(
            """INSERT INTO notifications (id, user_id, channel, title, body, is_read, created_at)
               VALUES (?, ?, 'in_app', ?, ?, 0, ?)""",
            (str(uuid.uuid4()), row["user_id"], f"COD Payment Collected — {order_id}", f"Cash payment of ₹{float(row['total_inr']):,.0f} recorded as COLLECTED.", now),
        )
        conn.execute(
            """INSERT INTO audit_logs (id, actor_user_id, action, resource, details_json, created_at)
               VALUES (?, ?, 'cod_cash_collected', 'orders', ?, ?)""",
            (str(uuid.uuid4()), admin["id"], json.dumps({"order_id": order_id, "amount_inr": row["total_inr"]}), now),
        )
    return {"ok": True, "order_id": order_id, "payment_status": "COLLECTED", "status": "delivered"}


@router.get("/coupons")
def admin_list_coupons(admin: dict = Depends(admin_only)) -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM coupons ORDER BY created_at DESC").fetchall()
    return {"items": [dict(r) for r in rows]}


@router.post("/coupons", status_code=201)
def admin_create_coupon(payload: CouponCreate, admin: dict = Depends(admin_only)) -> dict[str, Any]:
    code = payload.code.strip().upper()
    with get_conn() as conn:
        conn.execute(
            """INSERT OR REPLACE INTO coupons
               (code, discount_type, discount_value, minimum_order_inr, maximum_discount_inr, usage_limit, usage_count, enabled, created_at)
               VALUES (?, ?, ?, ?, ?, ?, 0, 1, ?)""",
            (code, payload.discount_type, payload.discount_value, payload.minimum_order_inr, payload.maximum_discount_inr, payload.usage_limit, _now_iso()),
        )
    return {"ok": True, "code": code}


@router.delete("/coupons/{code}")
def admin_delete_coupon(code: str, admin: dict = Depends(admin_only)) -> dict[str, Any]:
    with get_conn() as conn:
        conn.execute("DELETE FROM coupons WHERE UPPER(code) = ?", (code.strip().upper(),))
    return {"ok": True}


@router.get("/analytics")
def admin_analytics(admin: dict = Depends(admin_only)) -> dict[str, Any]:
    with get_conn() as conn:
        order_stats = conn.execute(
            """SELECT status, COUNT(*) AS count, ROUND(COALESCE(SUM(total_inr), 0), 2) AS total_inr
               FROM orders GROUP BY status"""
        ).fetchall()
        captured_rev = conn.execute(
            "SELECT COALESCE(SUM(amount_paise), 0) FROM payments WHERE status = 'captured'"
        ).fetchone()[0]
        low_stock = conn.execute(
            "SELECT id, title, stock_qty FROM products WHERE stock_qty <= 5 ORDER BY stock_qty ASC LIMIT 10"
        ).fetchall()
        top_cats = conn.execute(
            "SELECT category, COUNT(*) AS count FROM products GROUP BY category ORDER BY count DESC"
        ).fetchall()
    return {
        "orders_by_status": [dict(r) for r in order_stats],
        "captured_payment_revenue_inr": round(captured_rev / 100.0, 2),
        "low_stock_products": [dict(r) for r in low_stock],
        "products_by_category": [dict(r) for r in top_cats],
        "note": "Demo/sandbox orders are separated from captured gateway revenue.",
    }
