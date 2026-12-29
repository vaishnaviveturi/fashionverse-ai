"""SSRF-safe external product metadata extraction (JSON-LD schema.org + OpenGraph)."""

from __future__ import annotations

import hashlib
import html
import json
import re
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from app.core.config import get_settings
from app.core.ssrf import UnsafeURLError, validate_public_https_url
from app.schemas.product import CanonicalProduct, MoneyAmount

CURRENCY_MAP = {
    "₹": "INR",
    "INR": "INR",
    "RS": "INR",
    "$": "USD",
    "USD": "USD",
    "€": "EUR",
    "EUR": "EUR",
    "£": "GBP",
    "GBP": "GBP",
}


def _strip_text(value: Any, max_len: int = 1200) -> str | None:
    if value is None:
        return None
    text = html.unescape(str(value))
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_len] if text else None


def _parse_amount(value: Any) -> Decimal | None:
    if value is None:
        return None
    cleaned = re.sub(r"[^\d.]", "", str(value))
    if not cleaned:
        return None
    try:
        dec = Decimal(cleaned)
        return dec if dec >= 0 else None
    except InvalidOperation:
        return None


def _normalize_currency(raw: Any) -> str:
    if not raw:
        return "INR"
    key = str(raw).strip().upper().replace(".", "")
    return CURRENCY_MAP.get(key, "INR")


def _find_jsonld_product(soup: BeautifulSoup) -> dict[str, Any] | None:
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or script.get_text()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        candidates = data if isinstance(data, list) else [data]
        while candidates:
            item = candidates.pop(0)
            if not isinstance(item, dict):
                continue
            item_type = item.get("@type")
            types = item_type if isinstance(item_type, list) else [item_type]
            if any(str(t).lower() == "product" for t in types if t):
                return item
            if "@graph" in item and isinstance(item["@graph"], list):
                candidates.extend(item["@graph"])
    return None


def parse_html_to_canonical(html_text: str, source_url: str) -> tuple[CanonicalProduct, str]:
    """Parse untrusted HTML into a validated CanonicalProduct + content hash."""
    soup = BeautifulSoup(html_text, "html.parser")
    provenance: dict[str, str] = {}
    ld = _find_jsonld_product(soup) or {}

    def og(prop: str) -> str | None:
        tag = soup.find("meta", attrs={"property": prop}) or soup.find("meta", attrs={"name": prop})
        return _strip_text(tag["content"]) if tag and tag.get("content") else None

    # Title
    title = _strip_text(ld.get("name"), 300)
    if title:
        provenance["title"] = "json_ld"
    else:
        title = og("og:title") or (_strip_text(soup.title.string, 300) if soup.title and soup.title.string else None)
        provenance["title"] = "opengraph_or_title" if title else "missing"

    if not title:
        title = "Imported Product (Title Missing)"

    # Brand
    raw_brand = ld.get("brand")
    if isinstance(raw_brand, dict):
        brand = _strip_text(raw_brand.get("name"), 120)
    else:
        brand = _strip_text(raw_brand, 120)
    provenance["brand"] = "json_ld" if brand else "missing"

    # Description
    description = _strip_text(ld.get("description"), 2500)
    if description:
        provenance["description"] = "json_ld"
    else:
        description = og("og:description") or og("description")
        provenance["description"] = "opengraph" if description else "missing"

    # Price
    offers = ld.get("offers")
    offer = offers[0] if isinstance(offers, list) and offers else (offers if isinstance(offers, dict) else {})
    price_amount = _parse_amount(offer.get("price"))
    currency = _normalize_currency(offer.get("priceCurrency"))
    if price_amount is not None:
        provenance["price"] = "json_ld"
    else:
        og_price = og("product:price:amount") or og("og:price:amount")
        price_amount = _parse_amount(og_price)
        if price_amount is not None:
            currency = _normalize_currency(og("product:price:currency") or og("og:price:currency"))
            provenance["price"] = "opengraph"
        else:
            provenance["price"] = "missing"

    # Images
    images: list[str] = []
    ld_imgs = ld.get("image")
    if isinstance(ld_imgs, str):
        images.append(ld_imgs)
    elif isinstance(ld_imgs, list):
        images.extend([i for i in ld_imgs if isinstance(i, str)])
    og_img = og("og:image")
    if og_img and og_img not in images:
        images.append(og_img)
    valid_images = [img for img in images if img.startswith("https://")][:10]
    provenance["images"] = "json_ld_or_og" if valid_images else "missing"

    # Material / Colour
    colours: list[str] = []
    if ld.get("color"):
        c_val = _strip_text(ld["color"], 60)
        if c_val:
            colours.append(c_val)
    provenance["colours"] = "json_ld" if colours else "missing"

    materials: list[str] = []
    if ld.get("material"):
        m_val = _strip_text(ld["material"], 80)
        if m_val:
            materials.append(m_val)
    provenance["materials"] = "json_ld" if materials else "missing"

    host = urlparse(source_url).hostname or "external-merchant"
    merchant = host.replace("www.", "")
    extraction_status = "success" if (title and price_amount is not None) else "partial"

    product = CanonicalProduct(
        product_id=f"imp-{uuid.uuid4().hex[:10]}",
        title=title,
        brand=brand,
        category=_strip_text(ld.get("category"), 80) or "uncategorized",
        gender="unisex",
        description=description,
        price=MoneyAmount(amount=price_amount, currency=currency),  # type: ignore[arg-type]
        images=valid_images,  # type: ignore[arg-type]
        colours=colours,
        sizes=[],
        materials=materials,
        merchant=merchant,
        source_url=source_url,  # type: ignore[arg-type]
        verification_status="unverified",
        is_sample_data=False,
        extraction_status=extraction_status,  # type: ignore[arg-type]
        provenance=provenance,
    )
    meta_hash = hashlib.sha256(html_text.encode("utf-8", errors="ignore")).hexdigest()[:24]
    return product, meta_hash


async def fetch_and_extract_product(raw_url: str) -> tuple[CanonicalProduct, str]:
    """Validate URL against SSRF, fetch safely with size/timeout caps, and map to CanonicalProduct."""
    settings = get_settings()
    safe_url = validate_public_https_url(raw_url, resolve_dns=True)

    headers = {
        "User-Agent": "FASHIONVERSE-AI-Bot/1.0 (+educational-project; schema.org reader)",
        "Accept": "text/html,application/xhtml+xml;q=0.9",
    }
    timeout = httpx.Timeout(settings.url_fetch_timeout_seconds)

    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False, headers=headers) as client:
        current_url = safe_url
        for _ in range(3):
            async with client.stream("GET", current_url) as resp:
                if resp.status_code in (301, 302, 303, 307, 308):
                    loc = resp.headers.get("location")
                    if not loc:
                        raise RuntimeError("Redirect response lacked a Location header.")
                    current_url = validate_public_https_url(loc, resolve_dns=True)
                    continue
                if resp.status_code in (401, 403, 429):
                    raise RuntimeError(
                        f"Merchant site blocked automated reading (HTTP {resp.status_code}). Use manual entry below."
                    )
                resp.raise_for_status()
                chunks: list[bytes] = []
                total = 0
                async for chunk in resp.aiter_bytes():
                    total += len(chunk)
                    if total > settings.url_fetch_max_bytes:
                        raise RuntimeError("Page exceeded maximum allowed size for safe parsing.")
                    chunks.append(chunk)
                html_text = b"".join(chunks).decode("utf-8", errors="replace")
                return parse_html_to_canonical(html_text, current_url)

    raise UnsafeURLError("Too many redirects while fetching the URL.")
