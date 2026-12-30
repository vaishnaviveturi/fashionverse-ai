"""Pytest suite for FASHIONVERSE AI backend (auth, RBAC, SSRF, schema, RAG, commerce, AI)."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

# Point tests at an isolated temp SQLite database before importing app
_TMP_DB = Path(tempfile.gettempdir()) / "fashionverse_test.db"
if _TMP_DB.exists():
    _TMP_DB.unlink()
os.environ["SQLITE_PATH"] = str(_TMP_DB)
os.environ["APP_ENV"] = "development"
os.environ["GEMINI_API_KEY"] = ""
os.environ["INTEGRATION_ENCRYPTION_KEY"] = Fernet.generate_key().decode()
os.environ["RAZORPAY_MODE"] = "test"
os.environ["RAZORPAY_KEY_ID"] = ""
os.environ["RAZORPAY_KEY_SECRET"] = ""
os.environ["RAZORPAY_WEBHOOK_SECRET"] = ""
os.environ["ALLOW_LIVE_PAYMENTS"] = "false"

from app.core.config import get_settings  # noqa: E402
from app.core.ssrf import UnsafeURLError, validate_public_https_url  # noqa: E402
from app.db.database import get_conn, init_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.extraction_service import parse_html_to_canonical  # noqa: E402

get_settings.cache_clear()
init_db()
client = TestClient(create_app())


def _login(email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_health():
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "healthy"
    assert isinstance(body["unresolved_requirements"], list)
    assert body["unresolved_requirements"] == []


def test_catalog_and_filters():
    r = client.get("/api/v1/catalog/products?gender=women&sort=price_asc")
    assert r.status_code == 200
    data = r.json()
    assert data["total"] >= 5
    assert all(item["is_sample_data"] is True for item in data["items"])
    assert all(item["verification_status"] == "sample_seed" for item in data["items"])


def test_ssrf_guard_blocks_unsafe_urls():
    bad_urls = [
        "http://example.com/product",
        "https://localhost/admin",
        "https://127.0.0.1/secret",
        "https://169.254.169.254/latest/meta-data/",
        "https://10.0.0.5/internal",
        "https://192.168.1.1/router",
        "https://user:pass@example.com/item",
    ]
    for bad in bad_urls:
        with pytest.raises(UnsafeURLError):
            validate_public_https_url(bad, resolve_dns=False)


def test_jsonld_schema_extraction():
    html = """
    <html><head>
      <script type="application/ld+json">
      {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": "Organic Linen Tunic",
        "brand": {"@type": "Brand", "name": "Atelier Test"},
        "material": "100% Linen",
        "color": "Olive",
        "offers": {"price": "2490", "priceCurrency": "INR"}
      }
      </script>
    </head><body></body></html>
    """
    product, meta_hash = parse_html_to_canonical(html, "https://example.org/p/tunic")
    assert meta_hash
    assert product.title == "Organic Linen Tunic"
    assert product.brand == "Atelier Test"
    assert str(product.price.amount) == "2490"
    assert product.price.currency == "INR"
    assert product.verification_status == "unverified"
    assert product.provenance["price"] == "json_ld"
    assert product.sizes == []  # never fabricated


def test_auth_rbac_and_admin_isolation():
    cust_token = _login("demo@fashionverse.app", "Style@12345")
    admin_token = _login("admin@fashionverse.app", "Admin@12345")

    # Customer must be rejected from admin endpoints
    r_deny = client.get("/api/v1/admin/overview", headers={"Authorization": f"Bearer {cust_token}"})
    assert r_deny.status_code == 403

    # Admin succeeds
    r_ok = client.get("/api/v1/admin/overview", headers={"Authorization": f"Bearer {admin_token}"})
    assert r_ok.status_code == 200
    assert r_ok.json()["stats"]["products"] >= 10


def test_stylist_outfit_and_rag_audit():
    r = client.post(
        "/api/v1/stylist/chat",
        json={"message": "I need a pastel traditional-modern wedding outfit with minimal jewellery under ₹5,000."},
    )
    assert r.status_code == 200
    data = r.json()
    assert "weddings" in data["parsed_intent"]["occasions"]
    assert data["parsed_intent"]["budget_inr"] == 5000.0
    assert len(data["outfits"]) >= 1

    # Sustainability RAG audit checks
    audit = client.get("/api/v1/sustainability/audit/prod-street-cargo-stone")
    assert audit.status_code == 200
    ab = audit.json()
    assert ab["confidence_level"] in ("low", "medium", "insufficient_data")
    assert len(ab["unknown_fields"]) >= 3
    assert len(ab["citations"]) >= 1
    assert any("microfibre" in ind["detail"].lower() or "microplastic" in ind["detail"].lower() for ind in ab["estimated_indicators"])


def test_outfit_creator_and_iteration():
    gen = client.post(
        "/api/v1/creator/generate",
        json={
            "occasion": "office",
            "style": "minimalist",
            "preferred_colours": ["Cream", "Muted Olive", "Charcoal"],
            "budget_inr": 6000,
            "season": "summer",
            "gender": "women",
            "persona": {"body_type": "athletic", "skin_tone": "warm medium", "hair_style": "shoulder-length dark"},
            "render_image": False,
        },
    )
    assert gen.status_code == 200
    outfit = gen.json()
    assert outfit["is_ai_concept"] is True
    assert outfit["persona"]["body_type"] == "athletic"
    assert len(outfit["components"]) >= 3

    edited = client.post(
        "/api/v1/creator/iterate",
        json={"instruction": "Make it darker and swap footwear", "current_outfit": outfit, "regenerate_image": False},
    )
    assert edited.status_code == 200
    assert "Charcoal" in edited.json()["colour_palette"]


def _seed_purchasable_product(product_id: str = "prod-real-test-shirt", stock_qty: int = 5, price_inr: float = 1999.0) -> None:
    with get_conn() as conn:
        conn.execute(
            """INSERT OR REPLACE INTO products (
                   id, title, brand, merchant, category, subcategory, gender, description,
                   price_amount, currency, materials_json, colours_json, sizes_json,
                   occasions_json, styles_json, images_json, swatch_hex,
                   verification_status, is_sample_data, stock_qty, created_at, updated_at
               ) VALUES (
                   ?, 'Test Verified Cotton Shirt', 'Test Atelier', 'Test Merchant', 'tops', 'men-shirts', 'men',
                   'Unit-test purchasable SKU', ?, 'INR', '["cotton"]', '["White"]', '["M","L"]',
                   '["office"]', '["minimalist"]', '[]', '#EAE6DF',
                   'verified', 0, ?, '2026-12-29T00:00:00+00:00', '2026-12-29T00:00:00+00:00'
               )""",
            (product_id, price_inr, stock_qty),
        )


def test_commerce_wishlist_cart_checkout_flow():
    token = _login("demo@fashionverse.app", "Style@12345")
    headers = {"Authorization": f"Bearer {token}"}

    # Wishlist allows saving sample catalog items
    wl = client.post("/api/v1/wishlist/prod-linen-blazer-olive", headers=headers)
    assert wl.status_code == 200 and wl.json()["saved"] is True

    # Sample catalog items must NOT be purchasable
    sample_add = client.post(
        "/api/v1/cart",
        json={"product_id": "prod-linen-blazer-olive", "selected_size": "M", "quantity": 1},
        headers=headers,
    )
    assert sample_add.status_code == 409

    # Legacy fake sandbox checkout is permanently disabled (410 Gone)
    legacy = client.post("/api/v1/orders/checkout", json={}, headers=headers)
    assert legacy.status_code == 410

    # Real non-sample SKU with stock can be added to cart and updated up to available stock
    _seed_purchasable_product("prod-real-test-shirt", stock_qty=3, price_inr=1999.0)
    add = client.post(
        "/api/v1/cart",
        json={"product_id": "prod-real-test-shirt", "selected_size": "M", "quantity": 1},
        headers=headers,
    )
    assert add.status_code == 200, add.text
    cid = add.json()["cart_item_id"]

    # Over-stock update rejected cleanly
    assert client.patch(f"/api/v1/cart/{cid}", json={"quantity": 10}, headers=headers).status_code == 409
    assert client.patch(f"/api/v1/cart/{cid}", json={"quantity": 2}, headers=headers).status_code == 200

    # Address CRUD
    addr = client.post(
        "/api/v1/addresses",
        json={
            "label": "Home",
            "recipient_name": "Aarav Sharma",
            "address_line": "42 MG Road, Suite 5",
            "city": "Bengaluru",
            "state": "Karnataka",
            "pincode": "560001",
            "country": "India",
            "phone": "9876543210",
            "is_default": True,
        },
        headers=headers,
    )
    assert addr.status_code == 201, addr.text
    address_id = addr.json()["address_id"]

    # Without Razorpay test credentials, payment checkout honestly returns 503
    chk = client.post(
        "/api/v1/payments/checkout",
        json={"address_id": address_id, "shipping_method": "standard", "idempotency_key": "idem_unconfigured_0001"},
        headers=headers,
    )
    assert chk.status_code == 503

    # Cleanup cart item so later tests start clean
    assert client.delete(f"/api/v1/cart/{cid}", headers=headers).status_code == 200


def test_register_and_biometric_delete():
    reg = client.post(
        "/api/v1/auth/register",
        json={"full_name": "Test User", "email": "newuser@example.com", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    consent = client.post(
        "/api/v1/profile/consent",
        json={"consent_type": "photo_processing", "granted": True},
        headers=headers,
    )
    assert consent.status_code == 200

    deleted = client.delete("/api/v1/profile/biometric-data", headers=headers)
    assert deleted.status_code == 200


def test_forgot_reset_and_change_password_flow():
    email = "resetuser@example.com"
    reg = client.post(
        "/api/v1/auth/register",
        json={"full_name": "Reset User", "email": email, "password": "InitialPassword123!"},
    )
    assert reg.status_code == 201

    # Role mismatch rejected on login
    bad_role = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "InitialPassword123!", "expected_role": "admin"},
    )
    assert bad_role.status_code == 403

    # Request single-use recovery code (returned in development mode only)
    forgot = client.post("/api/v1/auth/forgot", json={"email": email, "role": "customer"})
    assert forgot.status_code == 200
    code = forgot.json()["dev_recovery_code"]

    # Reset with recovery code
    rst = client.post(
        "/api/v1/auth/reset",
        json={"email": email, "role": "customer", "recovery_code": code, "new_password": "UpdatedPassword456!"},
    )
    assert rst.status_code == 200

    # Reusing the same recovery code must fail
    reuse = client.post(
        "/api/v1/auth/reset",
        json={"email": email, "role": "customer", "recovery_code": code, "new_password": "AnotherPassword789!"},
    )
    assert reuse.status_code == 400

    # Login with new password & change password from account settings
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "UpdatedPassword456!", "expected_role": "customer"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]

    chg = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "UpdatedPassword456!", "new_password": "FinalPassword999!"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert chg.status_code == 200


def test_integrations_encryption_masking_and_rbac():
    cust_token = _login("demo@fashionverse.app", "Style@12345")
    admin_token = _login("admin@fashionverse.app", "Admin@12345")
    ch = {"Authorization": f"Bearer {cust_token}"}
    ah = {"Authorization": f"Bearer {admin_token}"}

    # Customer cannot view/manage integrations
    assert client.get("/api/v1/integrations", headers=ch).status_code == 403

    # Admin updates & stores encrypted key (never echoed raw)
    upd = client.put(
        "/api/v1/integrations/telegram",
        json={"enabled": True, "api_key": "123456789:ABCDEF_SECRET_TOKEN_XYZ", "rate_limit_per_min": 30},
        headers=ah,
    )
    assert upd.status_code == 200
    assert upd.json()["key_hint"] == "****_XYZ"
    assert "ABCDEF_SECRET" not in upd.text

    lst = client.get("/api/v1/integrations", headers=ah)
    assert lst.status_code == 200
    assert "ABCDEF_SECRET" not in lst.text

    val = client.post("/api/v1/integrations/telegram/validate", headers=ah)
    assert val.status_code == 200
    assert val.json()["status"] == "key_present_integrity_ok"

    # Reset key cleanly
    client.put("/api/v1/integrations/telegram", json={"enabled": False, "api_key": ""}, headers=ah)


def test_strict_gender_kids_multifacet_reviews_and_returns():
    # Strict Women excludes Men and Kids
    w = client.get("/api/v1/catalog/products?gender=women&include_unisex=false").json()
    assert w["total"] >= 5
    assert all(p["gender"] == "women" for p in w["items"])

    # Strict Men excludes Women and Kids
    m = client.get("/api/v1/catalog/products?gender=men&include_unisex=false").json()
    assert m["total"] >= 3
    assert all(p["gender"] == "men" for p in m["items"])

    # Kids returns boys & girls only
    k = client.get("/api/v1/catalog/products?gender=kids").json()
    assert k["total"] >= 4
    assert all(p["gender"] in ("kids_boys", "kids_girls") for p in k["items"])

    # Multi-facet filter: material=linen + has_cert=true
    mf = client.get("/api/v1/catalog/products?material=linen&has_cert=true").json()
    assert mf["total"] >= 1
    assert all(len(p["certifications"]) > 0 for p in mf["items"])

    # Review + Order Cancel flow (on a seeded unpaid order)
    token = _login("demo@fashionverse.app", "Style@12345")
    hdr = {"Authorization": f"Bearer {token}"}
    rev = client.post(
        "/api/v1/catalog/products/prod-linen-blazer-olive/reviews",
        json={"rating": 5, "comment": "Breathable weave for warm offices."},
        headers=hdr,
    )
    assert rev.status_code == 201
    revs = client.get("/api/v1/catalog/products/prod-linen-blazer-olive/reviews").json()
    assert revs["count"] >= 1

    order_id = "FV-TESTCANCEL01"
    with get_conn() as conn:
        uid = conn.execute("SELECT id FROM users WHERE email = 'demo@fashionverse.app'").fetchone()["id"]
        conn.execute(
            """INSERT OR REPLACE INTO orders
               (id, user_id, status, total_inr, items_snapshot_json, shipping_address_json,
                payment_mode, payment_status, created_at)
               VALUES (?, ?, 'confirmed', 1999.0, '[]', '{}', 'razorpay_test', 'unpaid', '2026-12-29T00:00:00+00:00')""",
            (order_id, uid),
        )
    can = client.post(f"/api/v1/orders/{order_id}/cancel", json={"reason": "Changed size preference"}, headers=hdr)
    assert can.status_code == 200 and can.json()["status"] == "completed"

    # Background job queue (auth required; render_image=False for fast deterministic test)
    anon_job = client.post(
        "/api/v1/jobs/outfit",
        json={"occasion": "college", "style": "casual", "preferred_colours": ["Cream"], "budget_inr": 3500, "season": "summer", "gender": "unisex", "render_image": False},
    )
    assert anon_job.status_code == 401
    job = client.post(
        "/api/v1/jobs/outfit",
        json={"occasion": "college", "style": "casual", "preferred_colours": ["Cream"], "budget_inr": 3500, "season": "summer", "gender": "unisex", "render_image": False},
        headers=hdr,
    )
    assert job.status_code == 202
    job_id = job.json()["job_id"]
    status = client.get(f"/api/v1/jobs/{job_id}", headers=hdr).json()
    assert status["status"] in ("queued", "running", "completed")


def test_coupons_recently_viewed_stock_analytics_and_payment_status():
    admin_token = _login("admin@fashionverse.app", "Admin@12345")
    cust_token = _login("demo@fashionverse.app", "Style@12345")
    ah = {"Authorization": f"Bearer {admin_token}"}
    ch = {"Authorization": f"Bearer {cust_token}"}

    # Coupon CRUD & server-side validation
    assert client.post(
        "/api/v1/admin/coupons",
        json={"code": "SAVE15", "discount_type": "percent", "discount_value": 15, "minimum_order_inr": 1000},
        headers=ah,
    ).status_code == 201
    cv = client.post("/api/v1/coupons/validate", json={"code": "SAVE15", "subtotal_inr": 2000})
    assert cv.status_code == 200 and cv.json()["discount_inr"] == 300.0
    assert client.delete("/api/v1/admin/coupons/SAVE15", headers=ah).status_code == 200

    # Recently viewed tracking
    assert client.post("/api/v1/recently-viewed/prod-linen-blazer-olive", headers=ch).status_code == 200
    rv = client.get("/api/v1/recently-viewed", headers=ch)
    assert rv.status_code == 200 and any(p["id"] == "prod-linen-blazer-olive" for p in rv.json()["items"])

    # Admin stock adjustment blocks sample items (409) and allows real merchant SKUs (200)
    assert client.patch("/api/v1/admin/products/prod-linen-blazer-olive/stock", json={"stock_qty": 12}, headers=ah).status_code == 409
    _seed_purchasable_product("prod-real-stock-check", stock_qty=5, price_inr=1200.0)
    st = client.patch("/api/v1/admin/products/prod-real-stock-check/stock", json={"stock_qty": 12}, headers=ah)
    assert st.status_code == 200 and st.json()["stock_qty"] == 12
    anl = client.get("/api/v1/admin/analytics", headers=ah)
    assert anl.status_code == 200 and "captured_payment_revenue_inr" in anl.json()

    # Non-secret payment status reports test config honestly
    ps = client.get("/api/v1/payments/status")
    assert ps.status_code == 200 and ps.json()["live_payments_enabled"] is False

    # Comma-separated category filtering (used by Clothing sidebar section)
    cl = client.get("/api/v1/catalog/products?category=dresses,tops,bottoms,outerwear,ethnic,sports")
    assert cl.status_code == 200 and cl.json()["total"] >= 10
    assert all(p["category"] not in ("footwear", "accessories") for p in cl.json()["items"])

    # User-scoped payment history requires auth and returns list
    assert client.get("/api/v1/payments/my").status_code == 401
    my_pay = client.get("/api/v1/payments/my", headers=ch)
    assert my_pay.status_code == 200 and isinstance(my_pay.json()["items"], list)


def test_razorpay_payments_security_and_webhooks(monkeypatch):
    monkeypatch.setenv("RAZORPAY_MODE", "test")
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_mock_key")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", "mock_secret_for_unit_test_only")
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", "mock_webhook_secret_only")
    get_settings.cache_clear()

    try:
        cust_token = _login("demo@fashionverse.app", "Style@12345")
        admin_token = _login("admin@fashionverse.app", "Admin@12345")
        ch = {"Authorization": f"Bearer {cust_token}"}
        ah = {"Authorization": f"Bearer {admin_token}"}

        # Customer forbidden from admin payments endpoint
        assert client.get("/api/v1/admin/payments", headers=ch).status_code == 403
        assert client.get("/api/v1/admin/payments", headers=ah).status_code == 200

        _seed_purchasable_product("prod-real-pay-sku", stock_qty=2, price_inr=1500.0)
        assert client.post(
            "/api/v1/cart",
            json={"product_id": "prod-real-pay-sku", "selected_size": "M", "quantity": 1},
            headers=ch,
        ).status_code == 200

        addrs = client.get("/api/v1/addresses", headers=ch).json()["items"]
        address_id = addrs[0]["id"]

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"id": "order_MockRzp001", "amount": 150000, "currency": "INR"}

        with patch("app.api.v1.payments.httpx.Client") as mock_client_cls:
            mock_http = mock_client_cls.return_value.__enter__.return_value
            mock_http.request.return_value = mock_resp
            chk = client.post(
                "/api/v1/payments/checkout",
                json={"address_id": address_id, "shipping_method": "standard", "idempotency_key": "idem_rzp_unit_0001"},
                headers=ch,
            )
            assert chk.status_code == 201, chk.text
            order_data = chk.json()
            assert order_data["provider_order_id"] == "order_MockRzp001"
            assert order_data["amount_paise"] == 150000

            # Idempotent retry returns same order without recreating
            chk_dup = client.post(
                "/api/v1/payments/checkout",
                json={"address_id": address_id, "shipping_method": "standard", "idempotency_key": "idem_rzp_unit_0001"},
                headers=ch,
            )
            assert chk_dup.status_code == 201
            assert chk_dup.json()["order_id"] == order_data["order_id"]

        # Stock reserved atomically (2 -> 1)
        with get_conn() as conn:
            qty = conn.execute("SELECT stock_qty FROM products WHERE id = 'prod-real-pay-sku'").fetchone()["stock_qty"]
            assert qty == 1

        # Invalid HMAC webhook rejected (400)
        wh_body = json.dumps({
            "event": "payment.captured",
            "payload": {"payment": {"entity": {"id": "pay_Mock001", "order_id": "order_MockRzp001", "amount": 150000, "currency": "INR"}}},
        }).encode()
        bad_wh = client.post(
            "/api/v1/payments/webhooks/razorpay",
            content=wh_body,
            headers={"Content-Type": "application/json", "X-Razorpay-Signature": "deadbeef" * 8, "x-razorpay-event-id": "evt_bad_1"},
        )
        assert bad_wh.status_code == 400

        # Valid signed webhook captures order once, duplicate event_id ignored
        sig = hmac.new(b"mock_webhook_secret_only", wh_body, hashlib.sha256).hexdigest()
        ok_wh = client.post(
            "/api/v1/payments/webhooks/razorpay",
            content=wh_body,
            headers={"Content-Type": "application/json", "X-Razorpay-Signature": sig, "x-razorpay-event-id": "evt_ok_1"},
        )
        assert ok_wh.status_code == 200 and ok_wh.json()["duplicate"] is False

        dup_wh = client.post(
            "/api/v1/payments/webhooks/razorpay",
            content=wh_body,
            headers={"Content-Type": "application/json", "X-Razorpay-Signature": sig, "x-razorpay-event-id": "evt_ok_1"},
        )
        assert dup_wh.status_code == 200 and dup_wh.json()["duplicate"] is True

        # Reusing event_id with tampered payload returns 409
        tampered = b"{}"
        tampered_sig = hmac.new(b"mock_webhook_secret_only", tampered, hashlib.sha256).hexdigest()
        assert client.post(
            "/api/v1/payments/webhooks/razorpay",
            content=tampered,
            headers={"Content-Type": "application/json", "X-Razorpay-Signature": tampered_sig, "x-razorpay-event-id": "evt_ok_1"},
        ).status_code == 409

        # Client callback HMAC is checked and provider state is fetched before accepting payment.
        callback_id = "pay_Mock001"
        callback_sig = hmac.new(
            b"mock_secret_for_unit_test_only",
            f"order_MockRzp001|{callback_id}".encode(),
            hashlib.sha256,
        ).hexdigest()
        verify_resp = MagicMock()
        verify_resp.status_code = 200
        verify_resp.json.return_value = {
            "id": callback_id, "order_id": "order_MockRzp001", "amount": 150000, "currency": "INR", "status": "captured"
        }
        with patch("app.api.v1.payments.httpx.Client") as mock_client_cls:
            mock_http = mock_client_cls.return_value.__enter__.return_value
            mock_http.request.return_value = verify_resp
            verified = client.post(
                "/api/v1/payments/verify",
                headers=ch,
                json={"razorpay_order_id": "order_MockRzp001", "razorpay_payment_id": callback_id, "razorpay_signature": callback_sig},
            )
        assert verified.status_code == 200 and verified.json()["status"] == "captured"

        # Admin refund uses the provider API and updates the local payment ledger.
        refund_resp = MagicMock()
        refund_resp.status_code = 200
        refund_resp.json.return_value = {"id": "rfnd_Mock001", "status": "processed"}
        with patch("app.api.v1.payments.httpx.Client") as mock_client_cls:
            mock_http = mock_client_cls.return_value.__enter__.return_value
            mock_http.post.return_value = refund_resp
            payments = client.get("/api/v1/admin/payments", headers=ah).json()["items"]
            payment_id = next(item["id"] for item in payments if item["provider_payment_id"] == callback_id)
            refunded = client.post(
                f"/api/v1/admin/payments/{payment_id}/refund",
                headers=ah,
                json={"reason": "Unit test refund", "idempotency_key": "refund_idempotency_key_01"},
            )
        assert refunded.status_code == 200 and refunded.json()["status"] == "processed"
        with get_conn() as conn:
            pay_state = conn.execute("SELECT status FROM payments WHERE id = ?", (payment_id,)).fetchone()["status"]
            order_state = conn.execute("SELECT payment_status FROM orders WHERE id = ?", (order_data["order_id"],)).fetchone()["payment_status"]
        assert pay_state == "refunded" and order_state == "refunded"

        # Failed payment webhook returns its reserved inventory exactly once.
        _seed_purchasable_product("prod-real-pay-fail", stock_qty=2, price_inr=900.0)
        assert client.post("/api/v1/cart", json={"product_id": "prod-real-pay-fail", "selected_size": "M", "quantity": 1}, headers=ch).status_code == 200
        mock_resp.json.return_value = {"id": "order_MockRzp002", "amount": 90000, "currency": "INR"}
        with patch("app.api.v1.payments.httpx.Client") as mock_client_cls:
            mock_http = mock_client_cls.return_value.__enter__.return_value
            mock_http.request.return_value = mock_resp
            failed_order = client.post(
                "/api/v1/payments/checkout",
                json={"address_id": address_id, "shipping_method": "standard", "idempotency_key": "idem_rzp_unit_fail_0002"},
                headers=ch,
            )
        assert failed_order.status_code == 201
        fail_body = json.dumps({
            "event": "payment.failed",
            "payload": {"payment": {"entity": {"id": "pay_Failed001", "order_id": "order_MockRzp002", "amount": 90000, "currency": "INR"}}},
        }).encode()
        fail_sig = hmac.new(b"mock_webhook_secret_only", fail_body, hashlib.sha256).hexdigest()
        failed_hook = client.post(
            "/api/v1/payments/webhooks/razorpay",
            content=fail_body,
            headers={"Content-Type": "application/json", "X-Razorpay-Signature": fail_sig, "x-razorpay-event-id": "evt_fail_1"},
        )
        assert failed_hook.status_code == 200
        with get_conn() as conn:
            restored = conn.execute("SELECT stock_qty FROM products WHERE id = 'prod-real-pay-fail'").fetchone()["stock_qty"]
        assert restored == 2
    finally:
        monkeypatch.delenv("RAZORPAY_KEY_ID", raising=False)
        monkeypatch.delenv("RAZORPAY_KEY_SECRET", raising=False)
        monkeypatch.delenv("RAZORPAY_WEBHOOK_SECRET", raising=False)
        get_settings.cache_clear()


def test_staging_seeds_public_catalog_without_demo_users(monkeypatch):
    staging_db = Path(tempfile.gettempdir()) / "fashionverse_staging_test.db"
    if staging_db.exists():
        staging_db.unlink()
    orig_db = os.environ.get("SQLITE_PATH")
    orig_env = os.environ.get("APP_ENV")
    try:
        monkeypatch.setenv("SQLITE_PATH", str(staging_db))
        monkeypatch.setenv("APP_ENV", "staging")
        get_settings.cache_clear()
        init_db()
        with get_conn() as conn:
            prod_count = conn.execute("SELECT COUNT(*) FROM products WHERE is_sample_data = 1").fetchone()[0]
            nonzero_stock = conn.execute("SELECT COUNT(*) FROM products WHERE is_sample_data = 1 AND stock_qty != 0").fetchone()[0]
            rag_count = conn.execute("SELECT COUNT(*) FROM rag_sources").fetchone()[0]
            user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        assert prod_count >= 16
        assert nonzero_stock == 0
        assert rag_count >= 4
        assert user_count == 0
    finally:
        if orig_db is not None:
            monkeypatch.setenv("SQLITE_PATH", orig_db)
        if orig_env is not None:
            monkeypatch.setenv("APP_ENV", orig_env)
        get_settings.cache_clear()
        if staging_db.exists():
            staging_db.unlink()


def test_virtual_studio_capabilities_tryon_and_video_honesty():
    caps = client.get("/api/v1/virtual-studio/capabilities")
    assert caps.status_code == 200
    body = caps.json()
    assert "female" in body["tier_1_photorealistic_model"]["supports_gender"]
    assert "runway_walk" in body["tier_1_photorealistic_model"]["views"]
    assert "three_quarter" in body["tier_1_photorealistic_model"]["views"]
    assert body["tier_3_image_to_video"]["available"] is False

    # Consent gate enforced when user photo is passed
    no_consent = client.post(
        "/api/v1/virtual-studio/try-on",
        json={
            "product_id": "prod-linen-blazer-olive",
            "user_photo_data_url": "data:image/png;base64,iVBORw0KGgo=",
            "consent_granted": False,
        },
    )
    assert no_consent.status_code == 403

    # Unconfigured try-on test forces IMAGE_GEN_PROVIDER=none explicitly
    with patch.dict(os.environ, {"IMAGE_GEN_PROVIDER": "none", "VTON_PROVIDER": "none"}):
        get_settings.cache_clear()
        try:
            tryon = client.post(
                "/api/v1/virtual-studio/try-on",
                json={
                    "product_id": "prod-linen-blazer-olive",
                    "model_gender": "female",
                    "body_type": "athletic",
                    "pose": "runway_walk",
                    "consent_granted": True,
                },
            )
            assert tryon.status_code == 200
            assert tryon.json()["ok"] is False
            assert tryon.json()["image_url"] is None
            assert tryon.json()["mode"] == "provider_unconfigured"
        finally:
            get_settings.cache_clear()

    # Video generation requires consent and honestly reports unconfigured state
    assert client.post("/api/v1/virtual-studio/generate-video", json={"consent_granted": False}).status_code == 403
    vid = client.post("/api/v1/virtual-studio/generate-video", json={"consent_granted": True})
    assert vid.status_code == 200
    assert vid.json()["ok"] is False
    assert vid.json()["video_url"] is None


def test_seller_marketplace_and_cod_only_checkout_flow():
    admin_tok = _login("admin@fashionverse.app", "Admin@12345")
    ah = {"Authorization": f"Bearer {admin_tok}"}

    # Register seller user + store application
    reg_user = client.post(
        "/api/v1/auth/register",
        json={"full_name": "Kala Seller", "email": "seller@example.com", "password": "SellerPassword123!"},
    )
    assert reg_user.status_code == 201
    sh = {"Authorization": f"Bearer {reg_user.json()['access_token']}"}

    apply_s = client.post(
        "/api/v1/sellers/register",
        json={"store_name": "Kala Weaves", "business_email": "kala@example.com", "phone": "9876543210"},
        headers=sh,
    )
    assert apply_s.status_code == 201
    seller_id = apply_s.json()["seller_id"]

    # Unapproved seller cannot list products
    assert client.post(
        "/api/v1/sellers/products",
        json={"title": "Blocked Draft", "brand": "Kala", "price_amount": 999, "stock_qty": 2},
        headers=sh,
    ).status_code == 403

    # Customer cannot approve sellers (RBAC)
    cust_tok = _login("demo@fashionverse.app", "Style@12345")
    ch = {"Authorization": f"Bearer {cust_tok}"}
    assert client.patch(f"/api/v1/admin/sellers/{seller_id}/status", json={"status": "approved"}, headers=ch).status_code == 403

    # Admin approves seller -> seller lists real product
    assert client.patch(f"/api/v1/admin/sellers/{seller_id}/status", json={"status": "approved"}, headers=ah).status_code == 200
    created_p = client.post(
        "/api/v1/sellers/products",
        json={"title": "Handwoven Cotton Kurta", "brand": "Kala Weaves", "category": "ethnic", "gender": "women", "price_amount": 1800, "stock_qty": 4},
        headers=sh,
    )
    assert created_p.status_code == 201
    pid = created_p.json()["product_id"]

    # Customer adds seller product to cart & completes COD-ONLY checkout
    assert client.post("/api/v1/cart", json={"product_id": pid, "selected_size": "M", "quantity": 1}, headers=ch).status_code == 200
    addr_list = client.get("/api/v1/addresses", headers=ch).json()["items"]
    addr_id = addr_list[0]["id"] if addr_list else client.post(
        "/api/v1/addresses",
        json={"label": "Home", "recipient_name": "Demo", "address_line": "10 Main Road", "city": "Hyderabad", "pincode": "500001", "phone": "9876543210"},
        headers=ch,
    ).json()["address_id"]

    cod = client.post(
        "/api/v1/orders/cod-checkout",
        json={"address_id": addr_id, "idempotency_key": "cod_idem_test_0001"},
        headers=ch,
    )
    assert cod.status_code == 201, cod.text
    order_id = cod.json()["order_id"]
    assert cod.json()["payment_mode"] == "cod"
    assert cod.json()["payment_status"] == "PENDING"
    assert cod.json()["total_inr"] == 1800.0

    # Stock atomically reserved (4 -> 3)
    with get_conn() as conn:
        assert conn.execute("SELECT stock_qty FROM products WHERE id = ?", (pid,)).fetchone()["stock_qty"] == 3

    # Admin marks COD cash collected -> seller sees collected earnings minus 10% fee
    assert client.post(f"/api/v1/admin/orders/{order_id}/cod-collected", headers=ah).status_code == 200
    me = client.get("/api/v1/sellers/me", headers=sh).json()
    assert me["metrics"]["collected_sales_inr"] == 1800.0
    assert me["metrics"]["platform_commission_inr"] == 180.0
    assert me["metrics"]["net_payout_eligible_inr"] == 1620.0

    # Verify payments/status honestly reports COD ONLY
    ps = client.get("/api/v1/payments/status").json()
    assert ps["payment_mode"] == "cod_only"
    assert ps["cod_enabled"] is True
    assert ps["online_payments_enabled"] is False
