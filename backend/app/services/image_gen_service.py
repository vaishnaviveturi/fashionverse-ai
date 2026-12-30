"""Resilient multi-provider photorealistic AI fashion image generation service.

Design:
- Pollinations is the MANDATORY primary provider:
    * Authenticated `gen.pollinations.ai/image/...` when POLLINATIONS_API_KEY is configured.
    * Classic free `image.pollinations.ai/prompt/...` when POLLINATIONS_API_KEY is unset.
- Strict resilience controls:
    * Parses HTTP Retry-After headers (integer seconds or HTTP-date).
    * Per-provider cooldown tracking to prevent hammering rate-limited endpoints.
    * Exponential backoff with jitter and bounded retries (transient 429/500/502/503/504 only).
    * Never retries permanent client errors (400/401/403/404/422) indefinitely.
    * In-flight request coalescing/deduplication by SHA-256 cache key.
    * Concurrency semaphore queue to cap simultaneous upstream requests.
    * Strict image validation (MIME type + magic bytes JPEG/PNG/WebP + minimum byte size).
- Secondary fallbacks activate ONLY when valid credentials are configured
  (HF_TOKEN, GEMINI_API_KEY, IMAGE_GEN_API_KEY, or AI_HORDE_API_KEY — never invalid anonymous keys).
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import os
import random
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

from app.core.config import get_settings

GENERATED_DIR = (
    Path("/tmp/fashionverse_generated_images")
    if os.environ.get("VERCEL")
    else Path(__file__).resolve().parents[2] / "generated_images"
)
SAFE_FILENAME_RE = re.compile(r"^[a-f0-9]{20}\.(jpg|png|webp)$")

TRANSIENT_HTTP_CODES = {408, 429, 500, 502, 503, 504}
PERMANENT_HTTP_CODES = {400, 401, 403, 404, 422}
MIN_VALID_IMAGE_BYTES = 4096
MAX_INLINE_RETRY_WAIT_SECONDS = 12.0
MAX_COOLDOWN_SECONDS = 120.0

BODY_TYPE_DESC = {
    "petite": "petite stature, balanced slim proportions",
    "slim": "slim lean build",
    "athletic": "athletic toned build with broad balanced shoulders",
    "average": "natural average build",
    "curvy": "curvy hourglass build with natural waist",
    "plus_size": "plus-size confident curvy build",
    "tall": "tall statuesque fashion model build",
}

SETTING_MAP = {
    "wedding": "bright sunlit heritage courtyard wedding venue with soft floral bokeh",
    "reception": "warm candlelit luxury reception hall with soft architectural backdrop",
    "festival": "warm golden-hour festive courtyard with subtle brass lanterns",
    "office": "minimalist daylight architectural studio office lobby",
    "interview": "clean neutral editorial concrete studio interior",
    "college": "sunlit contemporary campus walkway with soft greenery",
    "party": "softly lit upscale rooftop lounge at dusk",
    "birthday": "chic cream plaster boutique cafe interior with natural window light",
    "date": "warm evening cobblestone terrace with soft bokeh lights",
    "vacation": "breezy coastal Mediterranean stone terrace in golden afternoon light",
    "casual": "minimalist neutral cream studio cyclorama backdrop",
}


class ProviderRequestError(RuntimeError):
    """Structured upstream error distinguishing transient vs permanent failures."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        retryable: bool = False,
        retry_after_seconds: float | None = None,
        error_code: str = "upstream_error",
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable
        self.retry_after_seconds = retry_after_seconds
        self.error_code = error_code


@dataclass
class ImageGenResult:
    ok: bool
    image_url: str | None
    filename: str | None
    provider: str
    cached: bool
    note: str
    prompt_used: str
    error: str | None = None
    error_code: str | None = None
    retry_after_seconds: int | None = None
    cooldown_remaining_seconds: int = 0
    attempts: int = 0
    fallback_used: bool = False
    deduplicated: bool = False
    provider_status: str = "ok"


@dataclass
class _ProviderCooldownState:
    cooldown_until: float = 0.0
    last_error_code: str | None = None
    last_error_message: str | None = None
    last_success_at: str | None = None
    consecutive_failures: int = 0
    total_successes: int = 0
    total_failures: int = 0


_provider_states: dict[str, _ProviderCooldownState] = {}
_inflight_tasks: dict[str, asyncio.Task[ImageGenResult]] = {}
_inflight_lock = asyncio.Lock()
_semaphores: dict[str, tuple[int, int, asyncio.Semaphore]] = {}


def _get_state(provider: str) -> _ProviderCooldownState:
    if provider not in _provider_states:
        _provider_states[provider] = _ProviderCooldownState()
    return _provider_states[provider]


def _get_semaphore(provider: str, limit: int) -> asyncio.Semaphore:
    loop_id = id(asyncio.get_running_loop())
    entry = _semaphores.get(provider)
    if entry is None or entry[0] != loop_id or entry[1] != limit:
        sem = asyncio.Semaphore(limit)
        _semaphores[provider] = (loop_id, limit, sem)
        return sem
    return entry[2]


def _cooldown_remaining(provider: str) -> float:
    return max(0.0, _get_state(provider).cooldown_until - time.monotonic())


def _record_success(provider: str) -> None:
    st = _get_state(provider)
    st.cooldown_until = 0.0
    st.consecutive_failures = 0
    st.last_error_code = None
    st.last_error_message = None
    st.total_successes += 1
    st.last_success_at = datetime.now(timezone.utc).isoformat()


def _record_failure(
    provider: str,
    exc: ProviderRequestError,
    default_cooldown: float = 15.0,
) -> float:
    st = _get_state(provider)
    st.consecutive_failures += 1
    st.total_failures += 1
    st.last_error_code = exc.error_code
    st.last_error_message = str(exc)[:240]
    if exc.retry_after_seconds is not None:
        wait_s = min(max(1.0, exc.retry_after_seconds), MAX_COOLDOWN_SECONDS)
    elif exc.status_code in (429, 503):
        wait_s = min(default_cooldown * (2 ** min(st.consecutive_failures - 1, 3)), MAX_COOLDOWN_SECONDS)
    elif exc.status_code in (401, 403):
        wait_s = 60.0
    else:
        wait_s = 0.0
    if wait_s > 0:
        st.cooldown_until = max(st.cooldown_until, time.monotonic() + wait_s)
    return wait_s


def reset_image_gen_runtime_state() -> None:
    """Clear in-memory cooldowns, semaphores, and inflight map (for deterministic tests)."""
    _provider_states.clear()
    _inflight_tasks.clear()
    _semaphores.clear()


def _configured_fallbacks() -> list[str]:
    settings = get_settings()
    mode = settings.image_gen_fallback_provider.lower().strip()
    if mode == "none":
        return []
    candidates: list[str] = []
    if mode == "auto":
        if settings.comfyui_enabled and settings.comfyui_url:
            candidates.append("comfyui")
        if settings.hf_token:
            candidates.append("huggingface")
        if settings.gemini_api_key:
            candidates.append("gemini")
        if settings.image_gen_api_key and not (settings.hf_token or settings.gemini_api_key):
            candidates.append("openai")
        if settings.ai_horde_api_key:
            candidates.append("aihorde")
    elif mode in ("comfyui", "huggingface", "gemini", "openai", "aihorde"):
        if mode == "comfyui" and settings.comfyui_enabled and settings.comfyui_url:
            candidates.append("comfyui")
        elif mode == "huggingface" and (settings.hf_token or settings.image_gen_api_key):
            candidates.append("huggingface")
        elif mode == "gemini" and (settings.gemini_api_key or settings.image_gen_api_key):
            candidates.append("gemini")
        elif mode == "openai" and settings.image_gen_api_key:
            candidates.append("openai")
        elif mode == "aihorde" and settings.ai_horde_api_key:
            candidates.append("aihorde")
    return candidates


def get_image_provider_status() -> dict[str, Any]:
    """Return non-secret operational telemetry for Pollinations and configured fallbacks."""
    settings = get_settings()
    primary = settings.image_gen_provider.lower().strip()
    pol_st = _get_state("pollinations")
    pol_cd = int(round(_cooldown_remaining("pollinations")))
    fallbacks = _configured_fallbacks()
    return {
        "primary_provider": primary,
        "pollinations": {
            "endpoint_mode": "authenticated (gen.pollinations.ai)" if settings.pollinations_api_key else "classic_free (image.pollinations.ai)",
            "api_key_configured": bool(settings.pollinations_api_key),
            "max_retries": settings.pollinations_max_retries,
            "max_concurrency": settings.pollinations_max_concurrency,
            "cooldown_remaining_seconds": pol_cd,
            "consecutive_failures": pol_st.consecutive_failures,
            "last_error_code": pol_st.last_error_code,
            "last_error_message": pol_st.last_error_message,
            "last_success_at": pol_st.last_success_at,
            "total_successes": pol_st.total_successes,
            "total_failures": pol_st.total_failures,
        },
        "configured_fallbacks": fallbacks,
        "fallback_status": "configured" if fallbacks else "not_configured",
        "comfyui": {
            "enabled": settings.comfyui_enabled,
            "url": settings.comfyui_url if settings.comfyui_enabled else None,
            "note": "Local free GPU/CPU generation (requires your PC switched on and ComfyUI running).",
        },
    }


def parse_retry_after(header_value: str | None) -> float | None:
    """Parse HTTP Retry-After header (seconds or HTTP-date) safely."""
    if not header_value:
        return None
    raw = header_value.strip()
    try:
        secs = float(raw)
        return max(0.0, secs)
    except ValueError:
        pass
    try:
        target = parsedate_to_datetime(raw)
        if target.tzinfo is None:
            target = target.replace(tzinfo=timezone.utc)
        delta = (target - datetime.now(timezone.utc)).total_seconds()
        return max(0.0, delta)
    except Exception:
        return None


def validate_image_bytes(data: bytes, content_type: str = "") -> str:
    """Validate actual binary image magic bytes, content type, and minimum byte length."""
    if len(data) < MIN_VALID_IMAGE_BYTES:
        raise ProviderRequestError(
            f"Upstream returned an undersized payload ({len(data)} bytes); expected a valid image.",
            retryable=True,
            error_code="invalid_image_size",
        )
    ext: str | None = None
    if data.startswith(b"\xff\xd8\xff"):
        ext = "jpg"
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        ext = "png"
    elif len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        ext = "webp"
    if not ext:
        ctype_info = content_type or "unknown"
        raise ProviderRequestError(
            f"Upstream response is not a valid JPEG/PNG/WebP image (content-type: {ctype_info}).",
            retryable=False,
            error_code="invalid_image_signature",
        )
    return ext


def build_fashion_model_prompt(
    *,
    occasion: str,
    style: str,
    season: str,
    gender: str,
    colours: list[str],
    components: list[dict[str, Any]],
    persona: dict[str, Any] | None = None,
    notes: str = "",
    iteration_note: str = "",
) -> str:
    """Build a focused, photorealistic full-body editorial fashion prompt matching persona & request."""
    p = persona or {}

    gender_term = {
        "women": "woman",
        "men": "man",
        "unisex": "fashion model",
    }.get(gender.lower(), "fashion model")

    body_key = str(p.get("body_type") or "average").lower().replace(" ", "_").replace("-", "_")
    body_desc = BODY_TYPE_DESC.get(body_key, "natural well-proportioned build")

    skin_tone = str(p.get("skin_tone") or "").strip()
    hair_style = str(p.get("hair_style") or "").strip()
    ethnicity_or_region = str(p.get("model_persona") or "South Asian").strip()
    age_group = str(p.get("age_group") or "mid-20s").strip()
    accessories_pref = str(p.get("accessories") or "").strip()
    height_cm = p.get("height_cm")

    subject_parts = [f"full-body head-to-toe editorial fashion photograph of a realistic {age_group} {ethnicity_or_region} {gender_term}"]
    subject_parts.append(f"with {body_desc}")
    if height_cm:
        subject_parts.append(f"approx {int(height_cm)}cm tall")
    if skin_tone:
        subject_parts.append(f"{skin_tone} skin tone with natural realistic skin texture")
    if hair_style:
        subject_parts.append(f"{hair_style} hair")

    garment_bits: list[str] = []
    for comp in components[:5]:
        desc = str(comp.get("concept_description", "")).strip()
        if desc:
            garment_bits.append(desc)
    garment_text = "; ".join(garment_bits) if garment_bits else f"{style} {occasion} outfit"

    palette = ", ".join(colours[:4]) if colours else "cream, muted olive, charcoal"
    setting = next((v for k, v in SETTING_MAP.items() if k in occasion.lower()), "clean minimalist warm cream photography studio backdrop")

    extras: list[str] = []
    if accessories_pref:
        extras.append(f"wearing {accessories_pref}")
    if notes.strip():
        extras.append(notes.strip()[:260])
    if iteration_note.strip():
        extras.append(f"refinement: {iteration_note.strip()[:160]}")

    return (
        f"{', '.join(subject_parts)}. "
        f"Wearing a complete cohesive {style} outfit for a {season} {occasion}: {garment_text}. "
        f"Color palette: {palette}. "
        f"{(', '.join(extras) + '. ') if extras else ''}"
        f"Real adult human fashion model with natural skin pores, realistic facial anatomy, natural hands and fingers, realistic hair, detailed fabric drape, woven texture, stitching, matching footwear fully visible. "
        f"Setting: {setting}. "
        f"Shot on 85mm full-frame DSLR camera, editorial Vogue/Harper's Bazaar fashion photography, natural soft lighting, lifelike photorealistic photograph. "
        f"Strictly NO cartoon, NO anime, NO CGI, NO 3D render, NO Pixar, NO doll, NO toy, NO mannequin, NO robot, NO plastic skin, NO low-poly, NO illustration, NO wireframe, NO text, NO watermark."
    )


def _cache_key(prompt: str, provider: str, model: str) -> str:
    return hashlib.sha256(f"{provider}|{model}|{prompt}".encode("utf-8")).hexdigest()[:20]


def _mime_for_ext(ext: str) -> str:
    if ext == "png":
        return "image/png"
    if ext == "webp":
        return "image/webp"
    return "image/jpeg"


def _save_image_bytes(cache_id: str, data: bytes, ext: str) -> tuple[str, str]:
    GENERATED_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{cache_id}.{ext}"
    (GENERATED_DIR / filename).write_bytes(data)
    if os.environ.get("VERCEL"):
        b64 = base64.b64encode(data).decode("ascii")
        return filename, f"data:{_mime_for_ext(ext)};base64,{b64}"
    return filename, f"/api/v1/media/generated/{filename}"


def _find_cached(cache_id: str) -> tuple[str, str] | None:
    if not GENERATED_DIR.exists():
        return None
    for ext in ("jpg", "png", "webp"):
        candidate = GENERATED_DIR / f"{cache_id}.{ext}"
        if candidate.exists() and candidate.stat().st_size >= MIN_VALID_IMAGE_BYTES:
            if os.environ.get("VERCEL"):
                b64 = base64.b64encode(candidate.read_bytes()).decode("ascii")
                return candidate.name, f"data:{_mime_for_ext(ext)};base64,{b64}"
            return candidate.name, f"/api/v1/media/generated/{candidate.name}"
    return None


def _compact_prompt(prompt: str, max_len: int = 340) -> str:
    """Shorten verbose prompts cleanly while preserving the photorealistic / anti-cartoon directive."""
    cleaned = re.sub(r"\s+", " ", prompt).strip()
    if len(cleaned) <= max_len:
        return cleaned
    anti_cartoon = " photorealistic DSLR fashion photo, real adult human, no cartoon, no 3d, no anime, no mannequin."
    budget = max(80, max_len - len(anti_cartoon))
    return cleaned[:budget].rsplit(" ", 1)[0].rstrip(",;.") + "." + anti_cartoon


async def _generate_pollinations(prompt: str, seed: int) -> tuple[bytes, str, str, int]:
    """Primary Pollinations adapter with Retry-After, exponential backoff, and strict error handling."""
    settings = get_settings()
    remaining_cd = _cooldown_remaining("pollinations")
    if remaining_cd > 0:
        raise ProviderRequestError(
            f"Pollinations is cooling down after rate limiting. Retry after {int(round(remaining_cd))}s.",
            status_code=503,
            retryable=True,
            retry_after_seconds=remaining_cd,
            error_code="provider_cooldown",
        )

    use_auth = bool(settings.pollinations_api_key)
    max_retries = settings.pollinations_max_retries
    model = settings.image_gen_model or "flux"
    sem = _get_semaphore("pollinations", settings.pollinations_max_concurrency)

    encoded_full = quote(prompt[:820], safe="")
    encoded_compact = quote(_compact_prompt(prompt, 320), safe="")

    headers = {"User-Agent": "FASHIONVERSE-AI/1.0"}
    if use_auth:
        headers["Authorization"] = f"Bearer {settings.pollinations_api_key}"
        provider_label = f"pollinations:{model}"
    else:
        provider_label = "pollinations:classic_free"

    attempts = 0
    last_exc: ProviderRequestError | None = None

    async with sem:
        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=8.0), follow_redirects=True) as client:
            for attempt_idx in range(max_retries + 1):
                attempts = attempt_idx + 1
                curr_seed = (seed + attempt_idx * 17) % 999999
                if use_auth:
                    url = (
                        f"https://gen.pollinations.ai/image/{encoded_full}"
                        f"?model={quote(model)}&width=768&height=1024&seed={curr_seed}&nologo=true"
                    )
                else:
                    url = (
                        f"https://image.pollinations.ai/prompt/{encoded_compact}"
                        f"?width=512&height=768&nologo=true&seed={curr_seed}"
                    )

                try:
                    resp = await client.get(url, headers=headers)
                except (httpx.TimeoutException, httpx.NetworkError) as exc:
                    last_exc = ProviderRequestError(
                        f"Pollinations network/timeout error: {type(exc).__name__}.",
                        retryable=True,
                        error_code="network_timeout",
                    )
                    if attempt_idx < max_retries:
                        backoff = min((1.8 ** attempt_idx) + random.uniform(0.2, 0.7), MAX_INLINE_RETRY_WAIT_SECONDS)
                        await asyncio.sleep(backoff)
                        continue
                    _record_failure("pollinations", last_exc, default_cooldown=10.0)
                    raise last_exc from exc

                status = resp.status_code
                retry_after = parse_retry_after(resp.headers.get("Retry-After"))

                if status in PERMANENT_HTTP_CODES:
                    msg = (
                        "Pollinations API key rejected (HTTP 401/403). Check POLLINATIONS_API_KEY."
                        if status in (401, 403)
                        else f"Pollinations rejected this prompt/request permanently (HTTP {status})."
                    )
                    exc = ProviderRequestError(
                        msg,
                        status_code=status,
                        retryable=False,
                        error_code=f"http_{status}",
                    )
                    _record_failure("pollinations", exc)
                    raise exc

                if status == 402:
                    exc = ProviderRequestError(
                        "Pollinations free quota/balance limit reached (HTTP 402). Retry later or configure POLLINATIONS_API_KEY.",
                        status_code=402,
                        retryable=False,
                        retry_after_seconds=retry_after or 45.0,
                        error_code="quota_exceeded",
                    )
                    _record_failure("pollinations", exc, default_cooldown=45.0)
                    raise exc

                if status in TRANSIENT_HTTP_CODES:
                    msg = (
                        f"Pollinations is rate-limited right now (HTTP {status})"
                        + (f"; retry after {int(round(retry_after))}s." if retry_after is not None else ".")
                    )
                    last_exc = ProviderRequestError(
                        msg,
                        status_code=status,
                        retryable=True,
                        retry_after_seconds=retry_after,
                        error_code=f"http_{status}",
                    )
                    if attempt_idx < max_retries:
                        # Respect Retry-After only if short enough for interactive response; otherwise cool down immediately
                        if retry_after is not None and retry_after > MAX_INLINE_RETRY_WAIT_SECONDS:
                            _record_failure("pollinations", last_exc)
                            raise last_exc
                        delay = retry_after if retry_after is not None else min(
                            (2.0 ** attempt_idx) + random.uniform(0.25, 0.75),
                            MAX_INLINE_RETRY_WAIT_SECONDS,
                        )
                        await asyncio.sleep(delay)
                        continue
                    _record_failure("pollinations", last_exc, default_cooldown=15.0)
                    raise last_exc

                if status >= 400:
                    exc = ProviderRequestError(
                        f"Pollinations returned unexpected HTTP {status}.",
                        status_code=status,
                        retryable=False,
                        error_code=f"http_{status}",
                    )
                    _record_failure("pollinations", exc)
                    raise exc

                ctype = resp.headers.get("content-type", "")
                try:
                    ext = validate_image_bytes(resp.content, ctype)
                except ProviderRequestError as val_exc:
                    last_exc = val_exc
                    if val_exc.retryable and attempt_idx < max_retries:
                        await asyncio.sleep(1.5)
                        continue
                    _record_failure("pollinations", val_exc)
                    raise

                _record_success("pollinations")
                return resp.content, ext, provider_label, attempts

    final_exc = last_exc or ProviderRequestError("Pollinations generation failed.", error_code="unknown")
    raise final_exc


async def _generate_aihorde(prompt: str) -> tuple[bytes, str, str]:
    """Secondary AI Horde adapter — requires an explicit valid AI_HORDE_API_KEY (no invalid anonymous key)."""
    settings = get_settings()
    if not settings.ai_horde_api_key:
        raise ProviderRequestError(
            "AI_HORDE_API_KEY is not configured.",
            retryable=False,
            error_code="not_configured",
        )
    headers = {
        "apikey": settings.ai_horde_api_key,
        "Client-Agent": "FASHIONVERSE-AI:1.0:fashionverse",
        "Content-Type": "application/json",
    }
    short_prompt = _compact_prompt(prompt, 420)
    submit_payload = {
        "prompt": (
            f"{short_prompt} ### cartoon, anime, 3d render, cgi, pixar, doll, toy, plastic skin, low-poly, illustration, mannequin, robot, ugly, deformed face, bad hands, blurry, watermark, text, wireframe"
        ),
        "params": {
            "sampler_name": "k_euler_a",
            "cfg_scale": 7.0,
            "steps": 20,
            "width": 512,
            "height": 768,
            "n": 1,
        },
        "models": ["Deliberate", "Realistic Vision"],
        "nsfw": False,
        "censor_nsfw": True,
        "r2": True,
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        sub = await client.post("https://aihorde.net/api/v2/generate/async", headers=headers, json=submit_payload)
        if sub.status_code in PERMANENT_HTTP_CODES:
            raise ProviderRequestError(
                f"AI Horde rejected credentials/request (HTTP {sub.status_code}).",
                status_code=sub.status_code,
                retryable=False,
                error_code=f"http_{sub.status_code}",
            )
        sub.raise_for_status()
        job_id = sub.json().get("id")
        if not job_id:
            raise ProviderRequestError("AI Horde did not return a job ID.", error_code="invalid_response")

        for _ in range(12):
            await asyncio.sleep(5.0)
            chk = await client.get(f"https://aihorde.net/api/v2/generate/check/{job_id}", headers=headers)
            chk.raise_for_status()
            status = chk.json()
            if status.get("faulted"):
                raise ProviderRequestError("AI Horde worker faulted.", error_code="worker_fault")
            if status.get("done"):
                res = await client.get(f"https://aihorde.net/api/v2/generate/status/{job_id}", headers=headers)
                res.raise_for_status()
                gens = res.json().get("generations") or []
                if not gens:
                    raise ProviderRequestError("AI Horde completed with zero images.", error_code="empty_output")
                img_field = gens[0].get("img", "")
                model_used = gens[0].get("model", "sd")
                if img_field.startswith("http"):
                    img_resp = await client.get(img_field)
                    img_resp.raise_for_status()
                    data = img_resp.content
                    ctype = img_resp.headers.get("content-type", "image/webp")
                else:
                    data = base64.b64decode(img_field)
                    ctype = "image/webp"
                ext = validate_image_bytes(data, ctype)
                _record_success("aihorde")
                return data, ext, f"aihorde:{model_used}"

    raise ProviderRequestError("AI Horde queue timed out after 60s.", retryable=True, error_code="timeout")


async def _generate_gemini(prompt: str) -> tuple[bytes, str, str]:
    settings = get_settings()
    api_key = settings.gemini_api_key or settings.image_gen_api_key
    if not api_key:
        raise ProviderRequestError("GEMINI_API_KEY is not configured.", error_code="not_configured")
    model = settings.image_gen_model if settings.image_gen_provider == "gemini" and settings.image_gen_model else "gemini-2.5-flash-image"
    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseModalities": ["IMAGE"]},
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(endpoint, params={"key": api_key}, json=payload)
        if resp.status_code in PERMANENT_HTTP_CODES:
            raise ProviderRequestError(f"Gemini rejected request (HTTP {resp.status_code}). Check GEMINI_API_KEY & model.", status_code=resp.status_code, error_code=f"http_{resp.status_code}")
        resp.raise_for_status()
        data = resp.json()
    for cand in data.get("candidates", []):
        for part in cand.get("content", {}).get("parts", []):
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                raw = base64.b64decode(inline["data"])
                mime = inline.get("mimeType") or inline.get("mime_type") or "image/png"
                ext = validate_image_bytes(raw, mime)
                _record_success("gemini")
                return raw, ext, f"gemini:{model}"
    raise ProviderRequestError("Gemini response did not include image bytes (check model & billing tier).", error_code="empty_output")


async def _generate_huggingface(prompt: str) -> tuple[bytes, str, str]:
    settings = get_settings()
    token = settings.hf_token or settings.image_gen_api_key
    if not token:
        raise ProviderRequestError("HF_TOKEN is not configured.", error_code="not_configured")
    model = settings.image_gen_model if settings.image_gen_provider == "huggingface" and settings.image_gen_model else "black-forest-labs/FLUX.1-schnell"
    url = f"https://router.huggingface.co/hf-inference/models/{model}"
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            url,
            headers={"Authorization": f"Bearer {token}", "Accept": "image/png"},
            json={"inputs": prompt},
        )
        if resp.status_code in PERMANENT_HTTP_CODES:
            raise ProviderRequestError(f"Hugging Face rejected request (HTTP {resp.status_code}). Check HF_TOKEN.", status_code=resp.status_code, error_code=f"http_{resp.status_code}")
        if resp.status_code in TRANSIENT_HTTP_CODES:
            ra = parse_retry_after(resp.headers.get("Retry-After"))
            exc = ProviderRequestError(f"Hugging Face rate-limited/busy (HTTP {resp.status_code}).", status_code=resp.status_code, retryable=True, retry_after_seconds=ra, error_code=f"http_{resp.status_code}")
            _record_failure("huggingface", exc)
            raise exc
        resp.raise_for_status()
        ext = validate_image_bytes(resp.content, resp.headers.get("content-type", "image/png"))
        _record_success("huggingface")
        return resp.content, ext, f"huggingface:{model}"


async def _generate_openai(prompt: str) -> tuple[bytes, str, str]:
    settings = get_settings()
    key = settings.image_gen_api_key
    if not key:
        raise ProviderRequestError("IMAGE_GEN_API_KEY is not configured for OpenAI.", error_code="not_configured")
    model = settings.image_gen_model or "gpt-image-1"
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            "https://api.openai.com/v1/images/generations",
            headers={"Authorization": f"Bearer {key}"},
            json={"model": model, "prompt": prompt, "size": "1024x1536", "n": 1},
        )
        if resp.status_code in PERMANENT_HTTP_CODES:
            raise ProviderRequestError(f"OpenAI rejected request (HTTP {resp.status_code}). Check IMAGE_GEN_API_KEY.", status_code=resp.status_code, error_code=f"http_{resp.status_code}")
        resp.raise_for_status()
        body = resp.json()
    b64 = body["data"][0].get("b64_json")
    if not b64:
        raise ProviderRequestError("OpenAI response did not contain base64 image data.", error_code="empty_output")
    raw = base64.b64decode(b64)
    ext = validate_image_bytes(raw, "image/png")
    _record_success("openai")
    return raw, ext, f"openai:{model}"


async def _generate_comfyui(prompt: str, seed: int) -> tuple[bytes, str, str]:
    """Free local ComfyUI API adapter (Windows 11 AMD GPU / CPU fallback; requires local PC running)."""
    settings = get_settings()
    if not settings.comfyui_enabled:
        raise ProviderRequestError("COMFYUI_ENABLED is false.", error_code="not_configured")
    base = settings.comfyui_url.rstrip("/")
    ckpt = settings.comfyui_checkpoint or "v1-5-pruned-emaonly.safetensors"
    workflow = {
        "3": {"class_type": "KSampler", "inputs": {"seed": seed, "steps": 20, "cfg": 7.0, "sampler_name": "euler", "scheduler": "normal", "denoise": 1.0, "model": ["4", 0], "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["5", 0]}},
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"width": 512, "height": 768, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": "cartoon, anime, 3d render, cgi, toy, doll, mannequin, blurry, watermark, text, deformed hands", "clip": ["4", 1]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "fashionverse", "images": ["8", 0]}},
    }
    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=4.0)) as client:
        sub = await client.post(f"{base}/prompt", json={"prompt": workflow})
        if sub.status_code >= 400:
            raise ProviderRequestError(f"ComfyUI rejected workflow (HTTP {sub.status_code}). Check COMFYUI_CHECKPOINT.", status_code=sub.status_code, error_code="comfyui_error")
        prompt_id = sub.json().get("prompt_id")
        if not prompt_id:
            raise ProviderRequestError("ComfyUI did not return prompt_id.", error_code="comfyui_invalid_response")
        for _ in range(36):
            await asyncio.sleep(2.5)
            hist = await client.get(f"{base}/history/{prompt_id}")
            hist.raise_for_status()
            data = hist.json().get(prompt_id) or {}
            outputs = data.get("outputs") or {}
            for node_out in outputs.values():
                imgs = node_out.get("images") or []
                if imgs:
                    meta = imgs[0]
                    view = await client.get(
                        f"{base}/view",
                        params={"filename": meta["filename"], "subfolder": meta.get("subfolder", ""), "type": meta.get("type", "output")},
                    )
                    view.raise_for_status()
                    ext = validate_image_bytes(view.content, view.headers.get("content-type", "image/png"))
                    _record_success("comfyui")
                    return view.content, ext, f"comfyui:{ckpt}"
    raise ProviderRequestError("ComfyUI timed out waiting for local render.", retryable=True, error_code="timeout")


async def _run_fallback(fb_provider: str, prompt: str, seed: int = 42) -> tuple[bytes, str, str]:
    if fb_provider == "comfyui":
        return await _generate_comfyui(prompt, seed)
    if fb_provider == "huggingface":
        return await _generate_huggingface(prompt)
    if fb_provider == "gemini":
        return await _generate_gemini(prompt)
    if fb_provider == "openai":
        return await _generate_openai(prompt)
    if fb_provider == "aihorde":
        return await _generate_aihorde(prompt)
    raise ProviderRequestError(f"Unsupported fallback provider '{fb_provider}'.", error_code="unsupported_provider")


async def _execute_generation(prompt: str, cache_id: str, force_regenerate: bool) -> ImageGenResult:
    settings = get_settings()
    provider = settings.image_gen_provider.lower().strip()
    model = settings.image_gen_model

    seed = int(cache_id[:8], 16) % 999999
    if force_regenerate:
        seed = int(time.time()) % 999999

    attempts = 0
    primary_error: ProviderRequestError | None = None

    # 1. Primary provider execution (Pollinations stays primary unless admin explicitly changes IMAGE_GEN_PROVIDER)
    try:
        if provider == "pollinations":
            img_bytes, ext, used_label, attempts = await _generate_pollinations(prompt, seed)
            quality_note = (
                "Generated via Pollinations authenticated endpoint."
                if settings.pollinations_api_key
                else "Generated via Pollinations Classic free tier (zero cost; small watermark & rate limits may apply)."
            )
        elif provider == "comfyui":
            attempts = 1
            img_bytes, ext, used_label = await _generate_comfyui(prompt, seed)
            quality_note = f"Generated locally via free ComfyUI ({used_label}, zero API quota)."
        elif provider == "aihorde":
            attempts = 1
            img_bytes, ext, used_label = await _generate_aihorde(prompt)
            quality_note = f"Generated via AI Horde ({used_label})."
        elif provider == "gemini":
            attempts = 1
            img_bytes, ext, used_label = await _generate_gemini(prompt)
            quality_note = f"Generated via {used_label}."
        elif provider == "huggingface":
            attempts = 1
            img_bytes, ext, used_label = await _generate_huggingface(prompt)
            quality_note = f"Generated via {used_label}."
        elif provider == "openai":
            attempts = 1
            img_bytes, ext, used_label = await _generate_openai(prompt)
            quality_note = f"Generated via {used_label}."
        else:
            raise ProviderRequestError(f"Unsupported IMAGE_GEN_PROVIDER '{provider}'.", error_code="unsupported_provider")

        fname, url = _save_image_bytes(cache_id, img_bytes, ext)
        return ImageGenResult(
            ok=True,
            image_url=url,
            filename=fname,
            provider=used_label,
            cached=False,
            note=quality_note,
            prompt_used=prompt,
            attempts=attempts,
            fallback_used=False,
            provider_status="ok",
        )
    except ProviderRequestError as exc:
        primary_error = exc
        attempts = max(attempts, 1)
    except Exception as exc:
        primary_error = ProviderRequestError(str(exc), error_code="unexpected_error")
        attempts = max(attempts, 1)

    # 2. Only try explicitly configured, credential-backed secondary fallback providers
    fb_errors: list[str] = []
    for fb in _configured_fallbacks():
        if fb == provider:
            continue
        if _cooldown_remaining(fb) > 0:
            fb_errors.append(f"{fb}: cooling down ({int(round(_cooldown_remaining(fb)))}s)")
            continue
        try:
            img_bytes, ext, used_label = await _run_fallback(fb, prompt, seed)
            fname, url = _save_image_bytes(cache_id, img_bytes, ext)
            return ImageGenResult(
                ok=True,
                image_url=url,
                filename=fname,
                provider=used_label,
                cached=False,
                note=(
                    f"Primary provider ({provider}) was unavailable ({primary_error}); "
                    f"served via configured fallback {used_label}."
                ),
                prompt_used=prompt,
                attempts=attempts + 1,
                fallback_used=True,
                provider_status="fallback_ok",
            )
        except Exception as fb_exc:
            fb_errors.append(f"{fb}: {fb_exc}")

    # 3. Honest failure with retry/cooldown guidance (never substitute fake images)
    cd_rem = int(round(_cooldown_remaining(provider)))
    retry_after_out = int(round(primary_error.retry_after_seconds)) if primary_error and primary_error.retry_after_seconds is not None else (cd_rem or None)
    fb_hint = (
        f" Fallbacks attempted: {'; '.join(fb_errors)}."
        if fb_errors
        else " No secondary fallback provider credentials (HF_TOKEN / GEMINI_API_KEY / AI_HORDE_API_KEY) are configured."
    )
    if primary_error and primary_error.error_code == "provider_cooldown":
        p_status = "cooldown"
    elif primary_error and primary_error.status_code in (429, 503):
        p_status = "rate_limited"
    elif primary_error and primary_error.status_code in (401, 403):
        p_status = "auth_error"
    else:
        p_status = "error"

    return ImageGenResult(
        ok=False,
        image_url=None,
        filename=None,
        provider=provider,
        cached=False,
        note=(
            f"Image generation failed ({primary_error}).{fb_hint} "
            "No placeholder image was substituted — retry shortly or configure an API key."
        ),
        prompt_used=prompt,
        error=str(primary_error),
        error_code=primary_error.error_code if primary_error else "unknown",
        retry_after_seconds=retry_after_out,
        cooldown_remaining_seconds=cd_rem,
        attempts=attempts,
        fallback_used=False,
        provider_status=p_status,
    )


async def generate_fashion_image(prompt: str, force_regenerate: bool = False) -> ImageGenResult:
    """Generate (or serve cached / deduplicated inflight) photorealistic fashion image."""
    settings = get_settings()
    provider = settings.image_gen_provider.lower().strip()
    model = settings.image_gen_model

    if provider == "none":
        return ImageGenResult(
            ok=False,
            image_url=None,
            filename=None,
            provider="none",
            cached=False,
            note="Image generation is disabled (IMAGE_GEN_PROVIDER=none).",
            prompt_used=prompt,
            error="Provider disabled",
            error_code="provider_disabled",
            provider_status="disabled",
        )

    cache_id = _cache_key(prompt, provider, model)
    if not force_regenerate:
        cached = _find_cached(cache_id)
        if cached:
            fname, url = cached
            return ImageGenResult(
                ok=True,
                image_url=url,
                filename=fname,
                provider=provider,
                cached=True,
                note="Loaded from prompt cache (0 extra API requests used).",
                prompt_used=prompt,
                provider_status="cached",
            )

    # Coalesce duplicate concurrent requests for the exact same cache key
    inflight_key = f"{cache_id}:{'force' if force_regenerate else 'std'}"
    async with _inflight_lock:
        existing_task = _inflight_tasks.get(inflight_key)
        if existing_task is not None and not existing_task.done():
            task = existing_task
            joined_inflight = True
        else:
            task = asyncio.create_task(_execute_generation(prompt, cache_id, force_regenerate))
            _inflight_tasks[inflight_key] = task
            joined_inflight = False

    try:
        result = await task
    finally:
        if not joined_inflight:
            async with _inflight_lock:
                if _inflight_tasks.get(inflight_key) is task:
                    _inflight_tasks.pop(inflight_key, None)

    if joined_inflight:
        return ImageGenResult(
            ok=result.ok,
            image_url=result.image_url,
            filename=result.filename,
            provider=result.provider,
            cached=result.cached,
            note=result.note + " (Shared concurrent request.)",
            prompt_used=result.prompt_used,
            error=result.error,
            error_code=result.error_code,
            retry_after_seconds=result.retry_after_seconds,
            cooldown_remaining_seconds=result.cooldown_remaining_seconds,
            attempts=result.attempts,
            fallback_used=result.fallback_used,
            deduplicated=True,
            provider_status=result.provider_status,
        )
    return result
