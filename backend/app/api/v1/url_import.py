"""Product URL extraction & manual canonical entry endpoints."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from app.core.security import enforce_rate_limit, get_current_user
from app.core.ssrf import UnsafeURLError
from app.db.database import get_conn
from app.schemas.product import CanonicalProduct, MoneyAmount
from app.services.extraction_service import fetch_and_extract_product

router = APIRouter(prefix="/url-import", tags=["URL Extraction & Schema Mapping"])


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class URLImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(min_length=8, max_length=2048)


class ManualProductRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=2, max_length=300)
    brand: str | None = Field(default=None, max_length=120)
    category: str = Field(default="tops", max_length=80)
    gender: str = Field(default="unisex")
    description: str | None = Field(default=None, max_length=2500)
    price_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    currency: str = Field(default="INR")
    colours: list[str] = Field(default_factory=list)
    sizes: list[str] = Field(default_factory=list)
    materials: list[str] = Field(default_factory=list)
    merchant: str | None = Field(default=None, max_length=120)
    source_url: HttpUrl | None = None


def _persist_canonical_product(product: CanonicalProduct, user_id: str, meta_hash: str | None) -> None:
    now = _now_iso()
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO products (
                id, title, brand, category, gender, description,
                price_amount, discounted_price_amount, currency,
                images_json, colours_json, sizes_json, materials_json,
                occasions_json, styles_json, certifications_json,
                merchant, source_url, verification_status, is_sample_data,
                is_trending, is_new_arrival, rating, swatch_hex, accent_hex,
                provenance_json, extraction_status, created_at, updated_at,
                stock_qty, owner_user_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '[]', '[]', '[]', ?, ?, ?, 0, 0, 1, 0, '#6B705C', '#E6E0D6', ?, ?, ?, ?, 0, ?)""",
            (
                product.product_id,
                product.title,
                product.brand,
                product.category,
                product.gender,
                product.description,
                float(product.price.amount) if product.price.amount is not None else None,
                float(product.discounted_price.amount) if product.discounted_price and product.discounted_price.amount is not None else None,
                product.price.currency,
                json.dumps([str(u) for u in product.images]),
                json.dumps(product.colours),
                json.dumps(product.sizes),
                json.dumps(product.materials),
                product.merchant,
                str(product.source_url) if product.source_url else None,
                product.verification_status,
                json.dumps(product.provenance),
                product.extraction_status,
                now,
                now,
                user_id,
            ),
        )
        conn.execute(
            """INSERT INTO product_extraction_records
               (id, user_id, source_url, status, schema_version, error_message, raw_metadata_hash, created_at)
               VALUES (?, ?, ?, ?, ?, NULL, ?, ?)""",
            (
                str(uuid.uuid4()),
                user_id,
                str(product.source_url or "manual-entry"),
                product.extraction_status,
                product.schema_version,
                meta_hash,
                now,
            ),
        )


@router.get("/schema")
def get_canonical_schema() -> dict[str, Any]:
    """Return the active formal CanonicalProduct JSON Schema (v1.0.0)."""
    return {
        "version": "1.0.0",
        "schema": CanonicalProduct.model_json_schema(),
    }


@router.post("/extract")
async def extract_from_url(
    payload: URLImportRequest,
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    enforce_rate_limit(request, scope="url_import", limit_per_min=20)
    user_id = user["id"]
    try:
        product, meta_hash = await fetch_and_extract_product(payload.url)
        _persist_canonical_product(product, user_id, meta_hash)
        return {
            "ok": True,
            "product": product.model_dump(mode="json"),
            "notice": "Extracted via schema.org/OpenGraph metadata and validated against CanonicalProduct v1.0.0. Always verify live price on the merchant page.",
        }
    except UnsafeURLError as exc:
        with get_conn() as conn:
            conn.execute(
                """INSERT INTO product_extraction_records
                   (id, user_id, source_url, status, schema_version, error_message, raw_metadata_hash, created_at)
                   VALUES (?, ?, ?, 'failed', '1.0.0', ?, NULL, ?)""",
                (str(uuid.uuid4()), user_id, payload.url[:500], str(exc), _now_iso()),
            )
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        with get_conn() as conn:
            conn.execute(
                """INSERT INTO product_extraction_records
                   (id, user_id, source_url, status, schema_version, error_message, raw_metadata_hash, created_at)
                   VALUES (?, ?, ?, 'failed', '1.0.0', ?, NULL, ?)""",
                (str(uuid.uuid4()), user_id, payload.url[:500], str(exc)[:400], _now_iso()),
            )
        raise HTTPException(
            status_code=422,
            detail="Could not automatically extract product data. Review the URL and use manual entry if the merchant page does not expose product metadata.",
        ) from exc


@router.post("/manual")
def create_manual_product(
    payload: ManualProductRequest,
    user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Validate and save a manually entered product using the same CanonicalProduct schema."""
    gender = payload.gender if payload.gender in ("women", "men", "unisex") else "unisex"
    currency = payload.currency if payload.currency in ("INR", "USD", "EUR", "GBP") else "INR"
    product = CanonicalProduct(
        product_id=f"man-{uuid.uuid4().hex[:10]}",
        title=payload.title,
        brand=payload.brand,
        category=payload.category,
        gender=gender,  # type: ignore[arg-type]
        description=payload.description,
        price=MoneyAmount(amount=payload.price_amount, currency=currency),  # type: ignore[arg-type]
        colours=payload.colours,
        sizes=payload.sizes,
        materials=payload.materials,
        merchant=payload.merchant or "Manual Entry",
        source_url=payload.source_url,
        verification_status="manual_entry",
        is_sample_data=False,
        extraction_status="manual",
        provenance={"all_fields": "user_manual_entry"},
    )
    _persist_canonical_product(product, user["id"], None)
    return {"ok": True, "product": product.model_dump(mode="json")}


@router.get("/history")
def extraction_history(user: dict = Depends(get_current_user)) -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT id, source_url, status, schema_version, error_message, created_at
               FROM product_extraction_records WHERE user_id = ? ORDER BY created_at DESC LIMIT 25""",
            (user["id"],),
        ).fetchall()
    return {"items": [dict(r) for r in rows]}
