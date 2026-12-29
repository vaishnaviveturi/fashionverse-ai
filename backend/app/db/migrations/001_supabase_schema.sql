-- =============================================================================
-- FASHIONVERSE AI — Supabase PostgreSQL + pgvector + RLS Migration (v1.0.0)
-- Run in Supabase SQL Editor once your Supabase project is created.
-- Covers all 29 normalized entities from the approved Phase 1 architecture.
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "vector";

-- 1. Roles & Users
CREATE TABLE IF NOT EXISTS roles (
    id SMALLSERIAL PRIMARY KEY,
    name TEXT UNIQUE NOT NULL CHECK (name IN ('customer', 'admin', 'auditor'))
);
INSERT INTO roles (name) VALUES ('customer'), ('admin'), ('auditor') ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    full_name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    role_id SMALLINT NOT NULL REFERENCES roles(id) DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 2. Personalization & Measurements & Consent
CREATE TABLE IF NOT EXISTS user_preferences (
    user_id UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    aesthetics TEXT[] DEFAULT '{}',
    preferred_categories TEXT[] DEFAULT '{}',
    preferred_colours TEXT[] DEFAULT '{}',
    favourite_brands TEXT[] DEFAULT '{}',
    disliked_styles TEXT[] DEFAULT '{}',
    preferred_fabrics TEXT[] DEFAULT '{}',
    occasions TEXT[] DEFAULT '{}',
    clothing_size TEXT DEFAULT 'M',
    budget_min_inr NUMERIC(12,2) DEFAULT 500,
    budget_max_inr NUMERIC(12,2) DEFAULT 5000,
    location_city TEXT DEFAULT '',
    climate TEXT DEFAULT 'tropical',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS fashion_interests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    interest TEXT NOT NULL,
    weight NUMERIC(3,2) DEFAULT 1.0,
    UNIQUE(user_id, interest)
);

CREATE TABLE IF NOT EXISTS body_measurements (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID UNIQUE NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    height_cm NUMERIC(5,2) CHECK (height_cm BETWEEN 120 AND 230),
    chest_cm NUMERIC(5,2) CHECK (chest_cm BETWEEN 60 AND 180),
    waist_cm NUMERIC(5,2) CHECK (waist_cm BETWEEN 45 AND 160),
    hip_cm NUMERIC(5,2) CHECK (hip_cm BETWEEN 65 AND 180),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS user_consent_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    consent_type TEXT NOT NULL CHECK (consent_type IN ('photo_processing', 'ai_personalization', 'notifications', 'no_training_ack')),
    granted BOOLEAN NOT NULL,
    version TEXT NOT NULL DEFAULT '1.0',
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 3. Catalog, Provenance & Schema Versions
CREATE TABLE IF NOT EXISTS brands (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT UNIQUE NOT NULL,
    transparency_rating TEXT DEFAULT 'unknown',
    website_url TEXT
);

CREATE TABLE IF NOT EXISTS categories (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    parent_id UUID REFERENCES categories(id)
);

CREATE TABLE IF NOT EXISTS json_schema_versions (
    version TEXT PRIMARY KEY,
    schema_name TEXT NOT NULL,
    schema_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS products (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title TEXT NOT NULL,
    brand_id UUID REFERENCES brands(id),
    category_id UUID REFERENCES categories(id),
    gender TEXT NOT NULL DEFAULT 'unisex' CHECK (gender IN ('women', 'men', 'unisex')),
    description TEXT,
    price_amount NUMERIC(12,2) CHECK (price_amount >= 0),
    discounted_price_amount NUMERIC(12,2) CHECK (discounted_price_amount >= 0),
    currency TEXT NOT NULL DEFAULT 'INR',
    merchant TEXT,
    source_url TEXT,
    verification_status TEXT NOT NULL DEFAULT 'unverified'
        CHECK (verification_status IN ('verified', 'unverified', 'sample_seed', 'manual_entry')),
    is_sample_data BOOLEAN NOT NULL DEFAULT FALSE,
    is_trending BOOLEAN NOT NULL DEFAULT FALSE,
    is_new_arrival BOOLEAN NOT NULL DEFAULT FALSE,
    rating NUMERIC(3,2) DEFAULT 0 CHECK (rating BETWEEN 0 AND 5),
    embedding vector(384),
    search_tsv tsvector,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_products_category ON products(category_id);
CREATE INDEX IF NOT EXISTS idx_products_brand ON products(brand_id);
CREATE INDEX IF NOT EXISTS idx_products_tsv ON products USING GIN(search_tsv);

CREATE TABLE IF NOT EXISTS product_images (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    product_id UUID NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    image_url TEXT NOT NULL,
    is_primary BOOLEAN NOT NULL DEFAULT FALSE,
    sort_order INT NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS sizes (
    id SMALLSERIAL PRIMARY KEY,
    label TEXT UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS materials (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT UNIQUE NOT NULL,
    impact_tier TEXT DEFAULT 'unknown'
);

CREATE TABLE IF NOT EXISTS product_variants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    product_id UUID NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    sku TEXT UNIQUE,
    colour TEXT,
    size_id SMALLINT REFERENCES sizes(id),
    material_id UUID REFERENCES materials(id),
    price_amount NUMERIC(12,2),
    stock_qty INT NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS product_sources (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    product_id UUID NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    source_url TEXT NOT NULL,
    merchant TEXT,
    provenance JSONB NOT NULL DEFAULT '{}'::jsonb,
    extracted_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS product_extraction_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    source_url TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('success', 'partial', 'failed', 'manual')),
    schema_version TEXT REFERENCES json_schema_versions(version),
    error_message TEXT,
    raw_metadata_hash TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 4. AI Outfits & Recommendations
CREATE TABLE IF NOT EXISTS generated_outfits (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    occasion TEXT,
    style TEXT,
    prompt_text TEXT,
    concept_image_url TEXT,
    is_ai_concept BOOLEAN NOT NULL DEFAULT TRUE,
    estimated_budget_inr NUMERIC(12,2),
    verified_total_inr NUMERIC(12,2),
    colour_palette TEXT[] DEFAULT '{}',
    rationale TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS outfit_components (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    outfit_id UUID NOT NULL REFERENCES generated_outfits(id) ON DELETE CASCADE,
    slot_name TEXT NOT NULL,
    concept_description TEXT NOT NULL,
    target_colour TEXT,
    estimated_price_inr NUMERIC(12,2),
    matched_product_id UUID REFERENCES products(id) ON DELETE SET NULL,
    match_score NUMERIC(4,3)
);

CREATE TABLE IF NOT EXISTS recommendations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    product_id UUID REFERENCES products(id) ON DELETE CASCADE,
    outfit_id UUID REFERENCES generated_outfits(id) ON DELETE CASCADE,
    score NUMERIC(4,3) NOT NULL,
    explanation TEXT,
    feedback SMALLINT CHECK (feedback IN (-1, 0, 1)),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 5. Avatars & Virtual Try-On
CREATE TABLE IF NOT EXISTS avatars (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    mode TEXT NOT NULL DEFAULT 'parametric_3d' CHECK (mode IN ('parametric_3d', 'external_3d')),
    private_photo_path TEXT,
    config_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS virtual_tryon_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    avatar_id UUID REFERENCES avatars(id) ON DELETE SET NULL,
    product_id UUID REFERENCES products(id) ON DELETE SET NULL,
    outfit_id UUID REFERENCES generated_outfits(id) ON DELETE SET NULL,
    mode TEXT NOT NULL CHECK (mode IN ('3d_parametric', '2d_vton')),
    status TEXT NOT NULL DEFAULT 'ready',
    output_storage_path TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 6. RAG & Sustainability Intelligence
CREATE TABLE IF NOT EXISTS rag_sources (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title TEXT NOT NULL,
    publisher TEXT,
    source_url TEXT,
    pipeline TEXT NOT NULL CHECK (pipeline IN ('fashion', 'sustainability', 'product', 'size_fit', 'style')),
    trust_tier TEXT NOT NULL DEFAULT 'secondary',
    verified_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS rag_chunks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_id UUID NOT NULL REFERENCES rag_sources(id) ON DELETE CASCADE,
    pipeline TEXT NOT NULL,
    content TEXT NOT NULL,
    metadata JSONB DEFAULT '{}'::jsonb,
    embedding vector(384),
    search_tsv tsvector
);
CREATE INDEX IF NOT EXISTS idx_rag_chunks_pipeline ON rag_chunks(pipeline);
CREATE INDEX IF NOT EXISTS idx_rag_chunks_tsv ON rag_chunks USING GIN(search_tsv);

CREATE TABLE IF NOT EXISTS sustainability_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    product_id UUID NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    confidence_level TEXT NOT NULL CHECK (confidence_level IN ('high', 'medium', 'low', 'insufficient_data')),
    overview TEXT NOT NULL,
    verified_claims JSONB NOT NULL DEFAULT '[]'::jsonb,
    estimated_indicators JSONB NOT NULL DEFAULT '[]'::jsonb,
    unknown_fields JSONB NOT NULL DEFAULT '[]'::jsonb,
    citations JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 7. Commerce, Notifications & Audit
CREATE TABLE IF NOT EXISTS reviews (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    product_id UUID NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    rating SMALLINT NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT,
    is_sample_data BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS wishlist (
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    product_id UUID NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, product_id)
);

CREATE TABLE IF NOT EXISTS cart_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    product_id UUID NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    selected_size TEXT,
    selected_colour TEXT,
    quantity INT NOT NULL DEFAULT 1 CHECK (quantity > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS orders (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'confirmed' CHECK (status IN ('pending', 'confirmed', 'shipped', 'delivered', 'cancelled')),
    total_inr NUMERIC(12,2) NOT NULL CHECK (total_inr >= 0),
    items_snapshot JSONB NOT NULL,
    shipping_address JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS payments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    order_id UUID NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    provider TEXT NOT NULL DEFAULT 'sandbox',
    amount_inr NUMERIC(12,2) NOT NULL CHECK (amount_inr >= 0),
    status TEXT NOT NULL DEFAULT 'sandbox_paid',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS notifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    channel TEXT NOT NULL CHECK (channel IN ('in_app', 'whatsapp', 'gmail', 'outlook', 'telegram')),
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    resource TEXT NOT NULL,
    details JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- =============================================================================
-- Row-Level Security (RLS)
-- =============================================================================
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_preferences ENABLE ROW LEVEL SECURITY;
ALTER TABLE body_measurements ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_consent_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE avatars ENABLE ROW LEVEL SECURITY;
ALTER TABLE virtual_tryon_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE generated_outfits ENABLE ROW LEVEL SECURITY;
ALTER TABLE wishlist ENABLE ROW LEVEL SECURITY;
ALTER TABLE cart_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;

CREATE POLICY "users_own_profile" ON users FOR ALL USING (auth.uid() = id);
CREATE POLICY "users_own_prefs" ON user_preferences FOR ALL USING (auth.uid() = user_id);
CREATE POLICY "users_own_measurements" ON body_measurements FOR ALL USING (auth.uid() = user_id);
CREATE POLICY "users_own_consents" ON user_consent_records FOR ALL USING (auth.uid() = user_id);
CREATE POLICY "users_own_avatars" ON avatars FOR ALL USING (auth.uid() = user_id);
CREATE POLICY "users_own_tryons" ON virtual_tryon_sessions FOR ALL USING (auth.uid() = user_id);
CREATE POLICY "users_own_outfits" ON generated_outfits FOR ALL USING (auth.uid() = user_id);
CREATE POLICY "users_own_wishlist" ON wishlist FOR ALL USING (auth.uid() = user_id);
CREATE POLICY "users_own_cart" ON cart_items FOR ALL USING (auth.uid() = user_id);
CREATE POLICY "users_own_orders" ON orders FOR ALL USING (auth.uid() = user_id);
CREATE POLICY "users_own_notifications" ON notifications FOR ALL USING (auth.uid() = user_id);
