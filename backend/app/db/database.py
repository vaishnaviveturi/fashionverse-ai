"""SQLite local database layer mirroring Supabase PostgreSQL schema for immediate runnable dev."""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.seed_data import SAMPLE_BRANDS, SAMPLE_CATEGORIES, SAMPLE_PRODUCTS, SAMPLE_RAG_SOURCES
from app.schemas.product import CanonicalProduct

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    full_name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'customer',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_preferences (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    interests_json TEXT NOT NULL DEFAULT '[]',
    aesthetics_json TEXT NOT NULL DEFAULT '[]',
    preferred_categories_json TEXT NOT NULL DEFAULT '[]',
    preferred_colours_json TEXT NOT NULL DEFAULT '[]',
    favourite_brands_json TEXT NOT NULL DEFAULT '[]',
    disliked_styles_json TEXT NOT NULL DEFAULT '[]',
    budget_min_inr REAL NOT NULL DEFAULT 500,
    budget_max_inr REAL NOT NULL DEFAULT 5000,
    clothing_size TEXT NOT NULL DEFAULT 'M',
    preferred_fabrics_json TEXT NOT NULL DEFAULT '[]',
    occasions_json TEXT NOT NULL DEFAULT '[]',
    location_city TEXT NOT NULL DEFAULT '',
    climate TEXT NOT NULL DEFAULT 'tropical',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS body_measurements (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    height_cm REAL,
    chest_cm REAL,
    waist_cm REAL,
    hip_cm REAL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_consent_records (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    consent_type TEXT NOT NULL,
    granted INTEGER NOT NULL,
    version TEXT NOT NULL DEFAULT '1.0',
    recorded_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS categories (
    slug TEXT PRIMARY KEY,
    name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS brands (
    name TEXT PRIMARY KEY,
    transparency_rating TEXT NOT NULL DEFAULT 'unknown',
    website_url TEXT
);

CREATE TABLE IF NOT EXISTS json_schema_versions (
    version TEXT PRIMARY KEY,
    schema_name TEXT NOT NULL,
    schema_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    brand TEXT,
    category TEXT NOT NULL,
    gender TEXT NOT NULL DEFAULT 'unisex',
    description TEXT,
    price_amount REAL,
    discounted_price_amount REAL,
    currency TEXT NOT NULL DEFAULT 'INR',
    images_json TEXT NOT NULL DEFAULT '[]',
    colours_json TEXT NOT NULL DEFAULT '[]',
    sizes_json TEXT NOT NULL DEFAULT '[]',
    materials_json TEXT NOT NULL DEFAULT '[]',
    occasions_json TEXT NOT NULL DEFAULT '[]',
    styles_json TEXT NOT NULL DEFAULT '[]',
    certifications_json TEXT NOT NULL DEFAULT '[]',
    merchant TEXT,
    source_url TEXT,
    verification_status TEXT NOT NULL DEFAULT 'unverified',
    is_sample_data INTEGER NOT NULL DEFAULT 0,
    is_trending INTEGER NOT NULL DEFAULT 0,
    is_new_arrival INTEGER NOT NULL DEFAULT 0,
    rating REAL NOT NULL DEFAULT 0,
    swatch_hex TEXT DEFAULT '#6B705C',
    accent_hex TEXT DEFAULT '#E6E0D6',
    provenance_json TEXT NOT NULL DEFAULT '{}',
    extraction_status TEXT NOT NULL DEFAULT 'manual',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS product_extraction_records (
    id TEXT PRIMARY KEY,
    user_id TEXT,
    source_url TEXT NOT NULL,
    status TEXT NOT NULL,
    schema_version TEXT,
    error_message TEXT,
    raw_metadata_hash TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS generated_outfits (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    occasion TEXT,
    style TEXT,
    prompt_text TEXT,
    is_ai_concept INTEGER NOT NULL DEFAULT 1,
    estimated_budget_inr REAL,
    verified_total_inr REAL,
    colour_palette_json TEXT NOT NULL DEFAULT '[]',
    rationale TEXT,
    components_json TEXT NOT NULL DEFAULT '[]',
    image_note TEXT,
    concept_image_url TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rag_sources (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    publisher TEXT,
    source_url TEXT,
    pipeline TEXT NOT NULL,
    trust_tier TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rag_chunks (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES rag_sources(id) ON DELETE CASCADE,
    pipeline TEXT NOT NULL,
    content TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sustainability_reports (
    id TEXT PRIMARY KEY,
    product_id TEXT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    confidence_level TEXT NOT NULL,
    overview TEXT NOT NULL,
    verified_claims_json TEXT NOT NULL,
    estimated_indicators_json TEXT NOT NULL,
    unknown_fields_json TEXT NOT NULL,
    citations_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS avatars (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    mode TEXT NOT NULL DEFAULT 'parametric_3d',
    photo_filename TEXT,
    config_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS wishlist (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    product_id TEXT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    PRIMARY KEY (user_id, product_id)
);

CREATE TABLE IF NOT EXISTS cart_items (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    product_id TEXT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    selected_size TEXT,
    selected_colour TEXT,
    quantity INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'confirmed',
    total_inr REAL NOT NULL,
    items_snapshot_json TEXT NOT NULL,
    shipping_address_json TEXT NOT NULL,
    payment_mode TEXT NOT NULL DEFAULT 'sandbox',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notifications (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    channel TEXT NOT NULL DEFAULT 'in_app',
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS recommendation_feedback (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    product_id TEXT NOT NULL,
    feedback INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id TEXT PRIMARY KEY,
    actor_user_id TEXT,
    action TEXT NOT NULL,
    resource TEXT NOT NULL,
    details_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS password_reset_tokens (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS subcategories (
    slug TEXT PRIMARY KEY,
    category_slug TEXT NOT NULL,
    name TEXT NOT NULL,
    audience TEXT NOT NULL DEFAULT 'unisex'
);

CREATE TABLE IF NOT EXISTS integration_configs (
    provider TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    category TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 0,
    secret_ciphertext TEXT NOT NULL DEFAULT '',
    key_hint TEXT NOT NULL DEFAULT '',
    model_name TEXT NOT NULL DEFAULT '',
    rate_limit_per_min INTEGER NOT NULL DEFAULT 20,
    last_status TEXT NOT NULL DEFAULT 'unconfigured',
    last_checked_at TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS api_usage_logs (
    id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    endpoint TEXT NOT NULL,
    status_code INTEGER NOT NULL,
    latency_ms REAL NOT NULL DEFAULT 0,
    error_message TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reviews (
    id TEXT PRIMARY KEY,
    product_id TEXT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    user_name TEXT NOT NULL,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT NOT NULL DEFAULT '',
    verified_purchase INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS returns (
    id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    action_type TEXT NOT NULL CHECK (action_type IN ('cancel', 'return')),
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'requested',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS background_jobs (
    id TEXT PRIMARY KEY,
    user_id TEXT,
    job_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    payload_json TEXT NOT NULL DEFAULT '{}',
    result_json TEXT,
    error_message TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS addresses (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    label TEXT NOT NULL DEFAULT 'Home',
    recipient_name TEXT NOT NULL,
    address_line TEXT NOT NULL,
    city TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT '',
    pincode TEXT NOT NULL,
    country TEXT NOT NULL DEFAULT 'India',
    phone TEXT NOT NULL,
    is_default INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS product_variants (
    id TEXT PRIMARY KEY,
    product_id TEXT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    sku TEXT,
    size TEXT NOT NULL DEFAULT '',
    colour TEXT NOT NULL DEFAULT '',
    price_amount REAL,
    stock_qty INTEGER NOT NULL DEFAULT 0 CHECK (stock_qty >= 0),
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(product_id, size, colour)
);

CREATE TABLE IF NOT EXISTS order_items (
    id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    product_id TEXT REFERENCES products(id) ON DELETE SET NULL,
    variant_id TEXT REFERENCES product_variants(id) ON DELETE SET NULL,
    title_snapshot TEXT NOT NULL,
    sku_snapshot TEXT,
    selected_size TEXT,
    selected_colour TEXT,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price_inr REAL NOT NULL CHECK (unit_price_inr >= 0),
    line_total_inr REAL NOT NULL CHECK (line_total_inr >= 0)
);

CREATE TABLE IF NOT EXISTS payments (
    id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    provider TEXT NOT NULL,
    provider_order_id TEXT UNIQUE,
    provider_payment_id TEXT UNIQUE,
    amount_paise INTEGER NOT NULL CHECK (amount_paise >= 0),
    currency TEXT NOT NULL DEFAULT 'INR',
    status TEXT NOT NULL DEFAULT 'created',
    signature_verified INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS payment_webhook_events (
    event_id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    event_type TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL,
    received_at TEXT NOT NULL,
    processed_at TEXT,
    processing_status TEXT NOT NULL DEFAULT 'received'
);

CREATE TABLE IF NOT EXISTS payment_refunds (
    id TEXT PRIMARY KEY,
    payment_id TEXT NOT NULL REFERENCES payments(id) ON DELETE CASCADE,
    provider_refund_id TEXT UNIQUE,
    amount_paise INTEGER NOT NULL CHECK (amount_paise > 0),
    status TEXT NOT NULL DEFAULT 'pending',
    reason TEXT NOT NULL,
    created_by TEXT NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS coupons (
    code TEXT PRIMARY KEY,
    discount_type TEXT NOT NULL CHECK (discount_type IN ('percent', 'fixed')),
    discount_value REAL NOT NULL CHECK (discount_value > 0),
    minimum_order_inr REAL NOT NULL DEFAULT 0,
    maximum_discount_inr REAL,
    starts_at TEXT,
    expires_at TEXT,
    usage_limit INTEGER,
    usage_count INTEGER NOT NULL DEFAULT 0,
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS inventory_movements (
    id TEXT PRIMARY KEY,
    product_id TEXT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    variant_id TEXT REFERENCES product_variants(id) ON DELETE SET NULL,
    quantity_delta INTEGER NOT NULL,
    reason TEXT NOT NULL,
    actor_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    order_id TEXT REFERENCES orders(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sellers (
    id TEXT PRIMARY KEY,
    user_id TEXT UNIQUE NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    store_name TEXT NOT NULL,
    business_email TEXT NOT NULL,
    phone TEXT NOT NULL DEFAULT '',
    gst_or_tax_id TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    commission_pct REAL NOT NULL DEFAULT 10.0,
    payout_upi_or_bank TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS recently_viewed_products (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    product_id TEXT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    viewed_at TEXT NOT NULL,
    PRIMARY KEY (user_id, product_id)
);

CREATE INDEX IF NOT EXISTS idx_addresses_user ON addresses(user_id, is_default DESC, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_variants_product ON product_variants(product_id, is_active, size, colour);
CREATE INDEX IF NOT EXISTS idx_order_items_order ON order_items(order_id);
CREATE INDEX IF NOT EXISTS idx_payments_order ON payments(order_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_recently_viewed_user ON recently_viewed_products(user_id, viewed_at DESC);
"""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_db_path() -> Path:
    settings = get_settings()
    path = Path(settings.sqlite_path)
    if not path.is_absolute():
        if os.environ.get("VERCEL"):
            path = Path("/tmp") / path.name
        else:
            path = Path(__file__).resolve().parents[2] / path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(str(get_db_path()), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create tables and idempotently seed demo data on startup."""
    settings = get_settings()
    now = _now_iso()
    with get_conn() as conn:
        conn.executescript(SCHEMA_SQL)

        # Store Canonical Product JSON Schema v1.0.0
        schema_json = json.dumps(CanonicalProduct.model_json_schema())
        conn.execute(
            """INSERT OR REPLACE INTO json_schema_versions (version, schema_name, schema_json, created_at)
               VALUES (?, ?, ?, ?)""",
            ("1.0.0", "CanonicalProduct", schema_json, now),
        )

        # Idempotent schema upgrades preserving existing rows
        existing_cols = {r[1] for r in conn.execute("PRAGMA table_info(products)").fetchall()}
        if "subcategory" not in existing_cols:
            conn.execute("ALTER TABLE products ADD COLUMN subcategory TEXT NOT NULL DEFAULT ''")
        if "stock_qty" not in existing_cols:
            conn.execute("ALTER TABLE products ADD COLUMN stock_qty INTEGER NOT NULL DEFAULT 0")
        if "owner_user_id" not in existing_cols:
            conn.execute("ALTER TABLE products ADD COLUMN owner_user_id TEXT REFERENCES users(id) ON DELETE CASCADE")
        if "seller_id" not in existing_cols:
            conn.execute("ALTER TABLE products ADD COLUMN seller_id TEXT REFERENCES sellers(id) ON DELETE SET NULL")
        if "sku" not in existing_cols:
            conn.execute("ALTER TABLE products ADD COLUMN sku TEXT NOT NULL DEFAULT ''")
        cart_cols = {r[1] for r in conn.execute("PRAGMA table_info(cart_items)").fetchall()}
        if "variant_id" not in cart_cols:
            conn.execute("ALTER TABLE cart_items ADD COLUMN variant_id TEXT REFERENCES product_variants(id) ON DELETE SET NULL")
        order_cols = {r[1] for r in conn.execute("PRAGMA table_info(orders)").fetchall()}
        if "address_id" not in order_cols:
            conn.execute("ALTER TABLE orders ADD COLUMN address_id TEXT REFERENCES addresses(id) ON DELETE SET NULL")
        if "idempotency_key" not in order_cols:
            conn.execute("ALTER TABLE orders ADD COLUMN idempotency_key TEXT")
        if "payment_status" not in order_cols:
            conn.execute("ALTER TABLE orders ADD COLUMN payment_status TEXT NOT NULL DEFAULT 'unpaid'")
        if "shipping_method" not in order_cols:
            conn.execute("ALTER TABLE orders ADD COLUMN shipping_method TEXT NOT NULL DEFAULT 'unconfigured'")
        if "tracking_code" not in order_cols:
            conn.execute("ALTER TABLE orders ADD COLUMN tracking_code TEXT")
        if "cod_collected_at" not in order_cols:
            conn.execute("ALTER TABLE orders ADD COLUMN cod_collected_at TEXT")
        if "cod_collected_by" not in order_cols:
            conn.execute("ALTER TABLE orders ADD COLUMN cod_collected_by TEXT")
        if "coupon_code" not in order_cols:
            conn.execute("ALTER TABLE orders ADD COLUMN coupon_code TEXT")
        if "discount_inr" not in order_cols:
            conn.execute("ALTER TABLE orders ADD COLUMN discount_inr REAL NOT NULL DEFAULT 0")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_orders_idempotency ON orders(idempotency_key) WHERE idempotency_key IS NOT NULL")
        if settings.app_env in ("staging", "production"):
            conn.execute("UPDATE products SET stock_qty = 0 WHERE is_sample_data = 1")

        # Seed demo users (clearly documented dev accounts)
        demo_users = [
            ("user-superadmin-demo", "FASHIONVERSE Super Admin", "superadmin@fashionverse.app", "SuperAdmin@12345", "super_admin"),
            ("user-admin-demo", "FASHIONVERSE Admin", "admin@fashionverse.app", "Admin@12345", "admin"),
            ("user-customer-demo", "Aarav Sharma", "demo@fashionverse.app", "Style@12345", "customer"),
        ]
        for uid, name, email, pw, role in (demo_users if settings.app_env == "development" else []):
            existing = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
            if not existing:
                conn.execute(
                    """INSERT INTO users (id, full_name, email, password_hash, role, created_at)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (uid, name, email, hash_password(pw), role, now),
                )
                conn.execute(
                    """INSERT OR IGNORE INTO user_preferences (user_id, aesthetics_json, preferred_colours_json, occasions_json, updated_at)
                       VALUES (?, ?, ?, ?, ?)""",
                    (
                        uid,
                        json.dumps(["minimalist", "indo-western"]),
                        json.dumps(["Cream", "Muted Olive", "Charcoal"]),
                        json.dumps(["college", "office", "weddings"]),
                        now,
                    ),
                )
                conn.execute(
                    """INSERT INTO notifications (id, user_id, channel, title, body, is_read, created_at)
                       VALUES (?, ?, 'in_app', ?, ?, 0, ?)""",
                    (
                        str(uuid.uuid4()),
                        uid,
                        "Welcome to FASHIONVERSE AI",
                        "Explore the curated sample catalog, paste a product URL, style with the AI Stylist, or step into the 3D Runway Studio.",
                        now,
                    ),
                )

        for slug, name in SAMPLE_CATEGORIES:
            conn.execute(
                "INSERT OR IGNORE INTO categories (slug, name) VALUES (?, ?)", (slug, name)
            )
        conn.execute("INSERT OR IGNORE INTO categories (slug, name) VALUES ('sports', 'Sports & Gym')")

        seed_subcategories = [
            ("women-tops", "tops", "Women Tops & Shirts", "women"),
            ("women-dresses", "dresses", "Dresses & Co-ords", "women"),
            ("women-ethnic", "ethnic", "Kurtis, Sarees & Lehengas", "women"),
            ("men-shirts", "tops", "Men Shirts & Tees", "men"),
            ("men-ethnic", "ethnic", "Kurtas & Sherwanis", "men"),
            ("men-outerwear", "outerwear", "Suits, Blazers & Overshirts", "men"),
            ("unisex-basics", "tops", "Gender-Neutral Basics", "unisex"),
            ("boys-casual", "tops", "Boys Casual & Tees", "kids_boys"),
            ("boys-ethnic", "ethnic", "Boys Festive Kurta Sets", "kids_boys"),
            ("girls-dresses", "dresses", "Girls Frocks & Dresses", "kids_girls"),
            ("girls-ethnic", "ethnic", "Girls Ethnic & Lehenga Sets", "kids_girls"),
        ]
        for s_slug, c_slug, s_name, aud in seed_subcategories:
            conn.execute(
                "INSERT OR IGNORE INTO subcategories (slug, category_slug, name, audience) VALUES (?, ?, ?, ?)",
                (s_slug, c_slug, s_name, aud),
            )

        seed_integrations = [
            ("pollinations", "Pollinations AI Image Gen", "image_gen", 0, "free", "free_ready"),
            ("comfyui", "ComfyUI Local GPU/CPU Generator", "image_gen", 0, "local-checkpoint", "local_optional"),
            ("aihorde", "AI Horde Anonymous Fallback", "image_gen", 0, "sd-community", "free_ready"),
            ("gemini", "Google Gemini API", "llm", 0, "gemini-2.5-flash", "unconfigured"),
            ("huggingface", "Hugging Face Inference (FLUX)", "image_gen", 0, "black-forest-labs/FLUX.1-schnell", "unconfigured"),
            ("openai", "OpenAI Image / Chat API", "image_gen", 0, "gpt-image-1", "unconfigured"),
            ("whatsapp", "WhatsApp Business Cloud API", "notifications", 0, "", "unconfigured"),
            ("gmail", "Gmail API (OAuth)", "notifications", 0, "", "unconfigured"),
            ("ms_graph", "Microsoft Graph / Outlook", "notifications", 0, "", "unconfigured"),
            ("telegram", "Telegram Bot API", "notifications", 0, "", "unconfigured"),
            ("redis", "Redis Cache", "infrastructure", 0, "", "unconfigured"),
        ]
        for prov, dname, cat, enabled, model_n, lstat in seed_integrations:
            conn.execute(
                """INSERT OR IGNORE INTO integration_configs
                   (provider, display_name, category, enabled, secret_ciphertext, key_hint, model_name, rate_limit_per_min, last_status, updated_at)
                   VALUES (?, ?, ?, ?, '', '', ?, 20, ?, ?)""",
                (prov, dname, cat, enabled, model_n, lstat, now),
            )

        # Clearly labeled Kids (Boys & Girls) sample entries — honest empty images (no fabricated photos)
        kids_seed = [
            ("prod-kids-boys-kurta", "Boys Organic Cotton Festive Kurta Set", "IndiForm Studio", "ethnic", "boys-ethnic", "kids_boys", "Soft breathable handloom kurta-pajama set for boys ages 4–12. Sample seed record; no product photo attached.", 1290.0, ["Ivory", "Sage"], ["4-5Y", "6-7Y", "8-9Y", "10-12Y"], ["Organic Cotton"], ["festivals", "weddings"], ["traditional"], "#EDE6DB", "#6B705C"),
            ("prod-kids-boys-tee", "Boys Combed Cotton Graphic-Free Tee", "Sora Minimal", "tops", "boys-casual", "kids_boys", "Everyday durable crew tee for boys ages 4–12. Sample seed record; no product photo attached.", 590.0, ["Muted Olive", "Charcoal"], ["4-5Y", "6-7Y", "8-9Y", "10-12Y"], ["Organic Cotton"], ["casual", "sports", "college"], ["casual", "sporty"], "#6B705C", "#E6E0D6"),
            ("prod-kids-girls-dress", "Girls Tiered Linen-Blend Sundress", "Moss & Loom", "dresses", "girls-dresses", "kids_girls", "Airy summer sundress with soft cotton lining for girls ages 4–12. Sample seed record; no product photo attached.", 1190.0, ["Pastel Sage", "Cream"], ["4-5Y", "6-7Y", "8-9Y", "10-12Y"], ["Linen", "Organic Cotton"], ["casual", "birthdays", "vacations"], ["minimalist", "bohemian"], "#A9B49F", "#FAF7F2"),
            ("prod-kids-girls-ethnic", "Girls Pastel Block-Print Lehenga Set", "IndiForm Studio", "ethnic", "girls-ethnic", "kids_girls", "Lightweight festive cotton lehenga-choli set for girls ages 4–12. Sample seed record; no product photo attached.", 1890.0, ["Cream", "Warm Gold"], ["4-5Y", "6-7Y", "8-9Y", "10-12Y"], ["Cotton"], ["festivals", "weddings", "parties"], ["traditional"], "#C8B89E", "#FAF7F2"),
        ]
        seed_public_catalog = settings.app_env in ("development", "staging")
        for kp in (kids_seed if seed_public_catalog else []):
            conn.execute(
                """INSERT OR IGNORE INTO products (
                    id, title, brand, category, subcategory, gender, description,
                    price_amount, discounted_price_amount, currency,
                    images_json, colours_json, sizes_json, materials_json,
                    occasions_json, styles_json, certifications_json,
                    merchant, source_url, verification_status, is_sample_data,
                    is_trending, is_new_arrival, rating, stock_qty, swatch_hex, accent_hex,
                    provenance_json, extraction_status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, 'INR', '[]', ?, ?, ?, ?, ?, '[]', 'FASHIONVERSE Sample Catalog', NULL, 'sample_seed', 1, 0, 1, 0, 0, ?, ?, '{"catalog":"curated_sample_seed","image":"none_available"}', 'manual', ?, ?)""",
                (
                    kp[0], kp[1], kp[2], kp[3], kp[4], kp[5], kp[6], kp[7],
                    json.dumps(kp[8]), json.dumps(kp[9]), json.dumps(kp[10]),
                    json.dumps(kp[11]), json.dumps(kp[12]), kp[13], kp[14], now, now,
                ),
            )

        for bname, rating, url in (SAMPLE_BRANDS if seed_public_catalog else []):
            conn.execute(
                "INSERT OR IGNORE INTO brands (name, transparency_rating, website_url) VALUES (?, ?, ?)",
                (bname, rating, url),
            )

        for p in (SAMPLE_PRODUCTS if seed_public_catalog else []):
            existing = conn.execute("SELECT id, images_json FROM products WHERE id = ?", (p["id"],)).fetchone()
            imgs = json.dumps([p["image_url"]]) if p.get("image_url") else json.dumps([])
            if not existing:
                conn.execute(
                    """INSERT INTO products (
                        id, title, brand, category, gender, description,
                        price_amount, discounted_price_amount, currency,
                        images_json, colours_json, sizes_json, materials_json,
                        occasions_json, styles_json, certifications_json,
                        merchant, source_url, verification_status, is_sample_data,
                        is_trending, is_new_arrival, rating, swatch_hex, accent_hex,
                        provenance_json, extraction_status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        p["id"],
                        p["title"],
                        p["brand"],
                        p["category"],
                        p["gender"],
                        p["description"],
                        p["price_amount"],
                        p["discounted_price_amount"],
                        p["currency"],
                        imgs,
                        json.dumps(p["colours"]),
                        json.dumps(p["sizes"]),
                        json.dumps(p["materials"]),
                        json.dumps(p["occasions"]),
                        json.dumps(p["styles"]),
                        json.dumps(p["certifications"]),
                        p["merchant"],
                        None,
                        "sample_seed",
                        1,
                        1 if p["is_trending"] else 0,
                        1 if p["is_new_arrival"] else 0,
                        p["rating"],
                        p["swatch_hex"],
                        p["accent_hex"],
                        json.dumps({"catalog": "curated_sample_seed", "price": "sample_seed", "image": "pexels_representative_photo"}),
                        "manual",
                        now,
                        now,
                    ),
                )
            elif existing["images_json"] in ("[]", "", None) and p.get("image_url"):
                conn.execute(
                    "UPDATE products SET images_json = ?, provenance_json = ?, updated_at = ? WHERE id = ?",
                    (
                        imgs,
                        json.dumps({"catalog": "curated_sample_seed", "price": "sample_seed", "image": "pexels_representative_photo"}),
                        now,
                        p["id"],
                    ),
                )

        # Seed RAG sources & chunks
        for src in (SAMPLE_RAG_SOURCES if seed_public_catalog else []):
            conn.execute(
                """INSERT OR IGNORE INTO rag_sources (id, title, publisher, source_url, pipeline, trust_tier)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (src["id"], src["title"], src["publisher"], src["source_url"], src["pipeline"], src["trust_tier"]),
            )
            count = conn.execute("SELECT COUNT(*) FROM rag_chunks WHERE source_id = ?", (src["id"],)).fetchone()[0]
            if count == 0:
                for i, text in enumerate(src["chunks"]):
                    conn.execute(
                        "INSERT INTO rag_chunks (id, source_id, pipeline, content) VALUES (?, ?, ?, ?)",
                        (f"{src['id']}-c{i+1}", src["id"], src["pipeline"], text),
                    )

        # Sample catalog rows are not real merchant inventory and cannot be purchased.
        conn.execute("UPDATE products SET stock_qty = 0 WHERE is_sample_data = 1")
