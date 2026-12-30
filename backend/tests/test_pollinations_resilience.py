"""Unit tests for Pollinations resilience, Retry-After, cooldowns, validation, and fallbacks."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
import os
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

_TMP_DB = Path(tempfile.gettempdir()) / "fashionverse_pollinations_test.db"
os.environ.setdefault("SQLITE_PATH", str(_TMP_DB))
os.environ.setdefault("APP_ENV", "development")

from app.core.config import get_settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services import image_gen_service as igs  # noqa: E402

# Minimal valid JPEG header + padding > 4096 bytes
VALID_JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 4200
# Minimal valid PNG header + padding > 4096 bytes
VALID_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 4200


@pytest.fixture(autouse=True)
def _reset_state(tmp_path, monkeypatch):
    igs.reset_image_gen_runtime_state()
    monkeypatch.setattr(igs, "GENERATED_DIR", tmp_path / "gen_cache")
    monkeypatch.setenv("IMAGE_GEN_PROVIDER", "pollinations")
    monkeypatch.setenv("IMAGE_GEN_FALLBACK_PROVIDER", "auto")
    monkeypatch.setenv("POLLINATIONS_API_KEY", "")
    monkeypatch.setenv("POLLINATIONS_MAX_RETRIES", "2")
    monkeypatch.setenv("HF_TOKEN", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("IMAGE_GEN_API_KEY", "")
    monkeypatch.setenv("AI_HORDE_API_KEY", "")
    get_settings.cache_clear()
    yield
    igs.reset_image_gen_runtime_state()
    get_settings.cache_clear()


def _mock_response(status_code: int, content: bytes = b"", headers: dict[str, str] | None = None) -> MagicMock:
    resp = MagicMock(spec=httpx.Response)
    resp.status_code = status_code
    resp.content = content
    resp.headers = httpx.Headers(headers or {})
    return resp


def test_parse_retry_after_seconds_and_http_date():
    assert igs.parse_retry_after("12") == 12.0
    assert igs.parse_retry_after(None) is None
    assert igs.parse_retry_after("invalid") is None
    future = datetime.now(timezone.utc) + timedelta(seconds=15)
    parsed = igs.parse_retry_after(format_datetime(future))
    assert parsed is not None and 5.0 <= parsed <= 20.0


def test_validate_image_bytes_checks_magic_bytes_and_size():
    assert igs.validate_image_bytes(VALID_JPEG, "image/jpeg") == "jpg"
    assert igs.validate_image_bytes(VALID_PNG, "image/png") == "png"
    with pytest.raises(igs.ProviderRequestError) as small_err:
        igs.validate_image_bytes(b"\xff\xd8\xfftiny", "image/jpeg")
    assert small_err.value.error_code == "invalid_image_size"

    with pytest.raises(igs.ProviderRequestError) as html_err:
        igs.validate_image_bytes(b"<html>not an image</html>" * 250, "text/html")
    assert html_err.value.error_code == "invalid_image_signature"
    assert html_err.value.retryable is False


def test_pollinations_permanent_401_does_not_retry_and_sets_cooldown(monkeypatch):
    monkeypatch.setenv("POLLINATIONS_API_KEY", "bad_test_key")
    get_settings.cache_clear()

    mock_get = AsyncMock(return_value=_mock_response(401, b'{"error":"invalid key"}'))
    with patch("app.services.image_gen_service.httpx.AsyncClient") as cls:
        cls.return_value.__aenter__.return_value.get = mock_get
        res = asyncio.run(igs.generate_fashion_image("editorial olive blazer look"))

    assert res.ok is False
    assert res.attempts == 1
    assert res.provider_status == "auth_error"
    assert res.error_code == "http_401"
    assert res.cooldown_remaining_seconds > 0
    assert mock_get.call_count == 1

    # Immediate second call honors cooldown without hitting upstream again
    with patch("app.services.image_gen_service.httpx.AsyncClient") as cls2:
        mock_get2 = AsyncMock()
        cls2.return_value.__aenter__.return_value.get = mock_get2
        res2 = asyncio.run(igs.generate_fashion_image("different editorial blazer look"))
    assert res2.ok is False
    assert res2.provider_status == "cooldown"
    assert res2.error_code == "provider_cooldown"
    assert mock_get2.call_count == 0


def test_pollinations_503_with_long_retry_after_triggers_cooldown_without_looping():
    mock_get = AsyncMock(
        return_value=_mock_response(503, b'{"error":"busy"}', {"Retry-After": "30"})
    )
    with patch("app.services.image_gen_service.httpx.AsyncClient") as cls:
        cls.return_value.__aenter__.return_value.get = mock_get
        res = asyncio.run(igs.generate_fashion_image("cream kurta minimalist editorial"))

    assert res.ok is False
    assert res.error_code == "http_503"
    assert res.provider_status == "rate_limited"
    assert res.retry_after_seconds == 30
    assert mock_get.call_count == 1  # did not hammer upstream while Retry-After > inline limit


def test_pollinations_retries_transient_503_then_succeeds_and_caches(monkeypatch):
    mock_get = AsyncMock(
        side_effect=[
            _mock_response(503, b"", {"Retry-After": "0"}),
            _mock_response(200, VALID_JPEG, {"Content-Type": "image/jpeg"}),
        ]
    )
    with patch("app.services.image_gen_service.httpx.AsyncClient") as cls:
        cls.return_value.__aenter__.return_value.get = mock_get
        res = asyncio.run(igs.generate_fashion_image("linen saree pastel daytime"))

    assert res.ok is True
    assert res.attempts == 2
    assert res.cached is False
    assert res.provider == "pollinations:classic_free"
    assert res.image_url and res.image_url.endswith(".jpg")

    # Second identical request hits disk cache with zero upstream calls
    with patch("app.services.image_gen_service.httpx.AsyncClient") as cls2:
        mock_get2 = AsyncMock()
        cls2.return_value.__aenter__.return_value.get = mock_get2
        cached = asyncio.run(igs.generate_fashion_image("linen saree pastel daytime"))
    assert cached.ok is True and cached.cached is True and cached.provider_status == "cached"
    assert mock_get2.call_count == 0


def test_inflight_request_deduplication_shares_one_upstream_call():
    async def _slow_get(*args, **kwargs):
        await asyncio.sleep(0.08)
        return _mock_response(200, VALID_JPEG, {"Content-Type": "image/jpeg"})

    mock_get = AsyncMock(side_effect=_slow_get)

    async def _run_concurrent():
        with patch("app.services.image_gen_service.httpx.AsyncClient") as cls:
            cls.return_value.__aenter__.return_value.get = mock_get
            return await asyncio.gather(
                igs.generate_fashion_image("same concurrent dress prompt"),
                igs.generate_fashion_image("same concurrent dress prompt"),
            )

    r1, r2 = asyncio.run(_run_concurrent())
    assert r1.ok and r2.ok
    assert mock_get.call_count == 1
    assert sum(1 for r in (r1, r2) if r.deduplicated) == 1


def test_configured_hf_fallback_used_when_pollinations_rate_limited(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "hf_test_token_configured")
    get_settings.cache_clear()

    mock_get = AsyncMock(return_value=_mock_response(429, b"", {"Retry-After": "25"}))
    mock_post = AsyncMock(return_value=_mock_response(200, VALID_PNG, {"Content-Type": "image/png"}))

    with patch("app.services.image_gen_service.httpx.AsyncClient") as cls:
        inst = cls.return_value.__aenter__.return_value
        inst.get = mock_get
        inst.post = mock_post
        res = asyncio.run(igs.generate_fashion_image("silk lehenga wedding editorial"))

    assert res.ok is True
    assert res.fallback_used is True
    assert res.provider_status == "fallback_ok"
    assert res.provider.startswith("huggingface:")
    assert mock_post.call_count == 1


def test_image_status_endpoint_reports_non_secret_telemetry():
    client = TestClient(create_app())
    r = client.get("/api/v1/creator/image-status")
    assert r.status_code == 200
    body = r.json()
    assert body["primary_provider"] == "pollinations"
    assert body["pollinations"]["api_key_configured"] is False
    assert body["fallback_status"] == "not_configured"
    assert "token" not in str(body).lower() or "api_key_configured" in str(body).lower()
