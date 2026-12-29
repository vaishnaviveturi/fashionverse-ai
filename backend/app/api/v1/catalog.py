"""E-commerce product catalog, strict audience separation, multi-facet filters, reviews & comparison."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from app.core.security import get_current_user, get_optional_user
from app.db.database import get_conn

router = APIRouter(prefix="/catalog", tags=["Catalog"])


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class ReviewCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=1000)


def serialize_product(row: sqlite3.Row) -> dict[str, Any]:
    keys = row.keys()
    sample = bool(row["is_sample_data"])
    stock_qty = row["stock_qty"] if "stock_qty" in keys else 0
    if sample:
        stock_qty = 0
    return {
        "id": row["id"],
        "title": row["title"],
        "brand": row["brand"],
        "category": row["category"],
        "subcategory": row["subcategory"] if "subcategory" in keys else "",
        "gender": row["gender"],
        "description": row["description"],
        "price_amount": row["price_amount"],
        "discounted_price_amount": row["discounted_price_amount"],
        "currency": row["currency"],
        "images": json.loads(row["images_json"]),
        "colours": json.loads(row["colours_json"]),
        "sizes": json.loads(row["sizes_json"]),
        "materials": json.loads(row["materials_json"]),
        "occasions": json.loads(row["occasions_json"]),
        "styles": json.loads(row["styles_json"]),
        "certifications": json.loads(row["certifications_json"]),
        "merchant": row["merchant"],
        "source_url": row["source_url"],
        "verification_status": row["verification_status"],
        "is_sample_data": sample,
        "is_purchasable": not sample and stock_qty > 0,
        "is_trending": bool(row["is_trending"]),
        "is_new_arrival": bool(row["is_new_arrival"]),
        "rating": row["rating"],
        "stock_qty": stock_qty,
        "swatch_hex": row["swatch_hex"],
        "accent_hex": row["accent_hex"],
        "provenance": json.loads(row["provenance_json"]),
        "extraction_status": row["extraction_status"],
        "created_at": row["created_at"],
    }


@router.get("/categories")
def list_categories() -> list[dict[str, str]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT slug, name FROM categories ORDER BY name").fetchall()
    return [dict(r) for r in rows]


@router.get("/subcategories")
def list_subcategories(
    category: str | None = Query(default=None),
    audience: str | None = Query(default=None),
) -> list[dict[str, str]]:
    clauses: list[str] = []
    params: list[str] = []
    if category and category != "all":
        clauses.append("category_slug = ?")
        params.append(category)
    if audience and audience != "all":
        if audience == "kids":
            clauses.append("audience IN ('kids_boys', 'kids_girls')")
        else:
            clauses.append("audience = ?")
            params.append(audience)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT slug, category_slug, name, audience FROM subcategories {where_sql} ORDER BY name",
            params,
        ).fetchall()
    return [dict(r) for r in rows]


@router.get("/brands")
def list_brands() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT name, transparency_rating, website_url FROM brands ORDER BY name"
        ).fetchall()
    return [dict(r) for r in rows]


@router.get("/products")
def list_products(
    q: str | None = Query(default=None, max_length=120),
    category: str | None = Query(default=None),
    subcategory: str | None = Query(default=None),
    gender: str | None = Query(default=None),
    include_unisex: bool = Query(default=True),
    brand: str | None = Query(default=None),
    size: str | None = Query(default=None),
    colour: str | None = Query(default=None),
    material: str | None = Query(default=None),
    occasion: str | None = Query(default=None),
    style: str | None = Query(default=None),
    has_cert: bool | None = Query(default=None),
    in_stock: bool | None = Query(default=None),
    trending: bool | None = Query(default=None),
    new_arrival: bool | None = Query(default=None),
    min_price: float | None = Query(default=None, ge=0),
    max_price: float | None = Query(default=None, ge=0),
    sort: str = Query(default="featured", pattern="^(featured|price_asc|price_desc|rating|newest)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=24, ge=1, le=60),
    user: dict | None = Depends(get_optional_user),
) -> dict[str, Any]:
    clauses: list[str] = []
    params: list[Any] = []
    if user:
        clauses.append("(owner_user_id IS NULL OR owner_user_id = ?)")
        params.append(user["id"])
    else:
        clauses.append("owner_user_id IS NULL")

    if q:
        like = f"%{q.strip()}%"
        clauses.append("(title LIKE ? OR brand LIKE ? OR description LIKE ? OR materials_json LIKE ? OR styles_json LIKE ?)")
        params.extend([like, like, like, like, like])
    if category and category != "all":
        cat_list = [c.strip() for c in category.split(",") if c.strip()]
        if len(cat_list) == 1:
            clauses.append("category = ?")
            params.append(cat_list[0])
        elif cat_list:
            placeholders = ",".join("?" for _ in cat_list)
            clauses.append(f"category IN ({placeholders})")
            params.extend(cat_list)
    if subcategory and subcategory != "all":
        clauses.append("subcategory = ?")
        params.append(subcategory)

    # Strict audience separation: never mix men's inside women's or vice versa
    if gender and gender in ("women", "men", "unisex", "kids", "kids_boys", "kids_girls"):
        if gender == "women":
            clauses.append("gender IN ('women', 'unisex')" if include_unisex else "gender = 'women'")
        elif gender == "men":
            clauses.append("gender IN ('men', 'unisex')" if include_unisex else "gender = 'men'")
        elif gender == "kids":
            clauses.append("gender IN ('kids_boys', 'kids_girls')")
        else:
            clauses.append("gender = ?")
            params.append(gender)

    if brand and brand != "all":
        clauses.append("brand = ?")
        params.append(brand)
    if size and size != "all":
        clauses.append("LOWER(sizes_json) LIKE ?")
        params.append(f'%"{size.lower()}"%')
    if colour and colour != "all":
        clauses.append("LOWER(colours_json) LIKE ?")
        params.append(f"%{colour.lower()}%")
    if material and material != "all":
        clauses.append("LOWER(materials_json) LIKE ?")
        params.append(f"%{material.lower()}%")
    if occasion and occasion != "all":
        clauses.append("LOWER(occasions_json) LIKE ?")
        params.append(f'%"{occasion.lower()}"%')
    if style and style != "all":
        clauses.append("LOWER(styles_json) LIKE ?")
        params.append(f'%"{style.lower()}"%')
    if has_cert is True:
        clauses.append("certifications_json != '[]' AND certifications_json != ''")
    if in_stock is True:
        clauses.append("stock_qty > 0")
    if trending is True:
        clauses.append("is_trending = 1")
    if new_arrival is True:
        clauses.append("is_new_arrival = 1")
    if min_price is not None:
        clauses.append("COALESCE(discounted_price_amount, price_amount, 0) >= ?")
        params.append(min_price)
    if max_price is not None:
        clauses.append("COALESCE(discounted_price_amount, price_amount, 0) <= ?")
        params.append(max_price)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    order_map = {
        "featured": "is_trending DESC, rating DESC, created_at DESC",
        "price_asc": "COALESCE(discounted_price_amount, price_amount, 999999) ASC",
        "price_desc": "COALESCE(discounted_price_amount, price_amount, 0) DESC",
        "rating": "rating DESC",
        "newest": "created_at DESC",
    }
    order_sql = order_map[sort]
    offset = (page - 1) * page_size

    with get_conn() as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM products {where_sql}", params).fetchone()[0]
        rows = conn.execute(
            f"SELECT * FROM products {where_sql} ORDER BY {order_sql} LIMIT ? OFFSET ?",
            [*params, page_size, offset],
        ).fetchall()

    return {
        "items": [serialize_product(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "notice": "Items marked 'sample_seed' are curated demonstration data, not live merchant inventory.",
    }


@router.get("/products/{product_id}")
def get_product(product_id: str, user: dict | None = Depends(get_optional_user)) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Product not found.")
    if row["owner_user_id"] and (not user or row["owner_user_id"] != user["id"]):
        raise HTTPException(status_code=404, detail="Product not found.")
    return serialize_product(row)


@router.get("/products/{product_id}/reviews")
def list_product_reviews(product_id: str) -> dict[str, Any]:
    with get_conn() as conn:
        product = conn.execute(
            "SELECT id FROM products WHERE id = ? AND owner_user_id IS NULL", (product_id,)
        ).fetchone()
        if not product:
            raise HTTPException(status_code=404, detail="Product not found.")
        rows = conn.execute(
            """SELECT id, product_id, user_name, rating, comment, verified_purchase, created_at
               FROM reviews WHERE product_id = ? ORDER BY created_at DESC""",
            (product_id,),
        ).fetchall()
    items = [dict(r) for r in rows]
    avg = round(sum(r["rating"] for r in items) / len(items), 2) if items else None
    return {"items": items, "count": len(items), "average_rating": avg}


@router.post("/products/{product_id}/reviews", status_code=201)
def create_product_review(
    product_id: str,
    payload: ReviewCreateRequest,
    user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    now = _now_iso()
    rid = str(uuid.uuid4())
    with get_conn() as conn:
        prod = conn.execute(
            "SELECT id FROM products WHERE id = ? AND owner_user_id IS NULL", (product_id,)
        ).fetchone()
        if not prod:
            raise HTTPException(status_code=404, detail="Product not found.")
        u_row = conn.execute("SELECT full_name FROM users WHERE id = ?", (user["id"],)).fetchone()
        user_name = u_row["full_name"] if u_row else user["email"]
        orders = conn.execute(
            "SELECT items_snapshot_json FROM orders WHERE user_id = ? AND status != 'cancelled'",
            (user["id"],),
        ).fetchall()
        verified = any(product_id in o["items_snapshot_json"] for o in orders)
        conn.execute(
            """INSERT INTO reviews (id, product_id, user_id, user_name, rating, comment, verified_purchase, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (rid, product_id, user["id"], user_name, payload.rating, payload.comment.strip(), 1 if verified else 0, now),
        )
    return {
        "id": rid,
        "product_id": product_id,
        "user_name": user_name,
        "rating": payload.rating,
        "comment": payload.comment.strip(),
        "verified_purchase": verified,
        "created_at": now,
    }


@router.get("/compare")
def compare_products(
    ids: str = Query(..., description="Comma-separated product IDs (max 4)"),
    user: dict | None = Depends(get_optional_user),
) -> dict[str, Any]:
    id_list = [i.strip() for i in ids.split(",") if i.strip()][:4]
    if not id_list:
        raise HTTPException(status_code=400, detail="Provide at least one product ID.")
    placeholders = ",".join("?" for _ in id_list)
    visibility = "(owner_user_id IS NULL OR owner_user_id = ?)" if user else "owner_user_id IS NULL"
    params = [*id_list, user["id"]] if user else id_list
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT * FROM products WHERE id IN ({placeholders}) AND {visibility}", params
        ).fetchall()
    return {"items": [serialize_product(r) for r in rows]}
