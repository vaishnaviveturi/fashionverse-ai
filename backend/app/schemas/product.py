"""Canonical Product JSON Schema (v1.0.0) with strict validation & provenance."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

VerificationStatus = Literal["verified", "unverified", "sample_seed", "manual_entry"]
ExtractionStatus = Literal["success", "partial", "failed", "manual"]
CurrencyCode = Literal["INR", "USD", "EUR", "GBP"]


class MoneyAmount(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    currency: CurrencyCode = "INR"


class CanonicalProduct(BaseModel):
    """Canonical validated representation of any catalog or extracted fashion product."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default="1.0.0")
    product_id: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=1, max_length=300)
    brand: str | None = Field(default=None, max_length=120)
    category: str = Field(default="uncategorized", max_length=80)
    gender: Literal["women", "men", "unisex"] = "unisex"
    description: str | None = Field(default=None, max_length=4000)
    price: MoneyAmount = Field(default_factory=MoneyAmount)
    discounted_price: MoneyAmount | None = None
    images: list[HttpUrl] = Field(default_factory=list, max_length=20)
    colours: list[str] = Field(default_factory=list, max_length=20)
    sizes: list[str] = Field(default_factory=list, max_length=25)
    materials: list[str] = Field(default_factory=list, max_length=20)
    merchant: str | None = Field(default=None, max_length=120)
    source_url: HttpUrl | None = None
    verification_status: VerificationStatus = "unverified"
    is_sample_data: bool = False
    extraction_status: ExtractionStatus = "manual"
    provenance: dict[str, str] = Field(default_factory=dict)
    extracted_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
