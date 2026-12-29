"""Multi-provider photorealistic AI fashion image generation service.

Features:
- Persona-aware full-body fashion prompt builder (gender, body type, skin tone,
  hair, age vibe, style, occasion, season, colors, fabrics, accessories, user notes).
- Local disk caching by SHA-256 prompt hash to minimize API credit & rate-limit usage.
- Provider adapters:
    * pollinations (default free, zero-key; optional POLLINATIONS_API_KEY for gen.pollinations.ai)
    * gemini       (paid API key required; uses GEMINI_API_KEY or IMAGE_GEN_API_KEY)
    * huggingface  (free/paid HF_TOKEN via Hugging Face Inference API)
    * openai       (paid API key required via IMAGE_GEN_API_KEY)
    * none         (disabled)
- Honest result metadata (never substitutes stock photos or SVG wireframes as AI images).
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

from app.core.config import get_settings

import os

GENERATED_DIR = (
    Path("/tmp/fashionverse_generated_images")
    if os.environ.get("VERCEL")
    else Path(__file__).resolve().parents[2] / "generated_images"
)
SAFE_FILENAME_RE = re.compile(r"^[a-f0-9]{20}\.(jpg|png|webp)$")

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

    # Subject / persona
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

    # Outfit details directly derived from user request & structured components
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

    prompt = (
        f"{', '.join(subject_parts)}. "
        f"Wearing a complete cohesive {style} outfit for a {season} {occasion}: {garment_text}. "
        f"Color palette: {palette}. "
        f"{(', '.join(extras) + '. ') if extras else ''}"
        f"Real adult human fashion model with natural skin pores, realistic facial anatomy, natural hands and fingers, realistic hair, detailed fabric drape, woven texture, stitching, matching footwear fully visible. "
        f"Setting: {setting}. "
        f"Shot on 85mm full-frame DSLR camera, editorial Vogue/Harper's Bazaar fashion photography, natural soft lighting, lifelike photorealistic photograph. "
        f"Strictly NO cartoon, NO anime, NO CGI, NO 3D render, NO Pixar, NO doll, NO toy, NO mannequin, NO robot, NO plastic skin, NO low-poly, NO illustration, NO wireframe, NO text, NO watermark."
    )
    return prompt


def _cache_key(prompt: str, provider: str, model: str) -> str:
    digest = hashlib.sha256(f"{provider}|{model}|{prompt}".encode("utf-8")).hexdigest()[:20]
    return digest


def _detect_ext(data: bytes, content_type: str = "") -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n") or "png" in content_type.lower():
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return "jpg"


def _save_image_bytes(cache_id: str, data: bytes, content_type: str = "") -> tuple[str, str]:
    GENERATED_DIR.mkdir(parents=True, exist_ok=True)
    ext = _detect_ext(data, content_type)
    filename = f"{cache_id}.{ext}"
    out_path = GENERATED_DIR / filename
    out_path.write_bytes(data)
    # On serverless platforms (Vercel), /tmp is not shared across containers.
    # Return an inline base64 data URI so the generated image ALWAYS renders without cross-instance 404s.
    if os.environ.get("VERCEL"):
        mime = "image/png" if ext == "png" else "image/webp" if ext == "webp" else "image/jpeg"
        b64 = base64.b64encode(data).decode("ascii")
        return filename, f"data:{mime};base64,{b64}"
    return filename, f"/api/v1/media/generated/{filename}"


def _find_cached(cache_id: str) -> tuple[str, str] | None:
    if not GENERATED_DIR.exists():
        return None
    for ext in ("jpg", "png", "webp"):
        candidate = GENERATED_DIR / f"{cache_id}.{ext}"
        if candidate.exists() and candidate.stat().st_size > 2048:
            if os.environ.get("VERCEL"):
                mime = "image/png" if ext == "png" else "image/webp" if ext == "webp" else "image/jpeg"
                b64 = base64.b64encode(candidate.read_bytes()).decode("ascii")
                return candidate.name, f"data:{mime};base64,{b64}"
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


async def _generate_pollinations(prompt: str, seed: int) -> tuple[bytes, str, str]:
    settings = get_settings()
    encoded_full = quote(prompt[:820], safe="")
    encoded_compact = quote(_compact_prompt(prompt, 320), safe="")
    attempts = (
        [(f"https://gen.pollinations.ai/image/{encoded_full}?model={quote(settings.image_gen_model or 'flux')}&width=768&height=1024&seed={seed}&nologo=true", {"Authorization": f"Bearer {settings.pollinations_api_key}"}, f"pollinations:{settings.image_gen_model or 'flux'}")]
        if settings.pollinations_api_key
        else [
            (f"https://image.pollinations.ai/prompt/{encoded_compact}?width=512&height=768&nologo=true&seed={seed}", {"User-Agent": "FASHIONVERSE-AI/1.0"}, "pollinations:free"),
            (f"https://image.pollinations.ai/prompt/{encoded_compact}?width=512&height=768&nologo=true&seed={(seed + 13) % 999999}", {"User-Agent": "FASHIONVERSE-AI/1.0"}, "pollinations:free"),
            (f"https://image.pollinations.ai/prompt/{encoded_compact}?width=512&height=512&nologo=true&seed={(seed + 29) % 999999}", {"User-Agent": "FASHIONVERSE-AI/1.0"}, "pollinations:free"),
        ]
    )

    last_err: Exception | None = None
    async with httpx.AsyncClient(timeout=35.0, follow_redirects=True) as client:
        for idx, (url, headers, provider_label) in enumerate(attempts):
            try:
                resp = await client.get(url, headers=headers)
                if resp.status_code in (429, 502, 503, 504) and idx + 1 < len(attempts):
                    last_err = RuntimeError(f"Pollinations transient HTTP {resp.status_code}")
                    await asyncio.sleep(2.5)
                    continue
                if resp.status_code == 402:
                    raise RuntimeError("Pollinations free tier limit reached (~1 image / 45s per IP).")
                if resp.status_code == 503:
                    raise RuntimeError("Pollinations free image pool temporarily busy (HTTP 503).")
                resp.raise_for_status()
                ctype = resp.headers.get("content-type", "")
                if "image" not in ctype.lower() or len(resp.content) < 4096:
                    raise RuntimeError(f"Unexpected non-image response from Pollinations ({ctype}, {len(resp.content)} bytes).")
                return resp.content, ctype, provider_label
            except Exception as exc:
                last_err = exc
                if idx + 1 < len(attempts):
                    await asyncio.sleep(2.0)
                    continue
    raise RuntimeError(str(last_err or "Pollinations failed."))


async def _generate_aihorde(prompt: str) -> tuple[bytes, str, str]:
    """Free, zero-key anonymous fallback via AI Horde (uses faster SD1.5 photorealistic workers)."""
    headers = {
        "apikey": "0000000000",
        "Client-Agent": "FASHIONVERSE-AI:1.0:student-project",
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
            "steps": 18,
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
        sub.raise_for_status()
        job_id = sub.json().get("id")
        if not job_id:
            raise RuntimeError("AI Horde did not return a job ID.")

        # Poll up to ~65 seconds (anonymous queue varies with worker availability)
        for _ in range(13):
            await asyncio.sleep(5.0)
            chk = await client.get(f"https://aihorde.net/api/v2/generate/check/{job_id}", headers=headers)
            chk.raise_for_status()
            status = chk.json()
            if status.get("faulted"):
                raise RuntimeError("AI Horde worker faulted while generating image.")
            if status.get("done"):
                res = await client.get(f"https://aihorde.net/api/v2/generate/status/{job_id}", headers=headers)
                res.raise_for_status()
                gens = res.json().get("generations") or []
                if not gens:
                    raise RuntimeError("AI Horde completed with zero images.")
                img_field = gens[0].get("img", "")
                model_used = gens[0].get("model", "sd")
                if img_field.startswith("http"):
                    img_resp = await client.get(img_field)
                    img_resp.raise_for_status()
                    return img_resp.content, img_resp.headers.get("content-type", "image/webp"), f"aihorde:{model_used}"
                return base64.b64decode(img_field), "image/webp", f"aihorde:{model_used}"

    raise RuntimeError("AI Horde anonymous queue timed out after 65s. Try retrying shortly.")


async def _generate_gemini(prompt: str) -> tuple[bytes, str, str]:
    settings = get_settings()
    api_key = settings.image_gen_api_key or settings.gemini_api_key
    if not api_key:
        raise RuntimeError("No GEMINI_API_KEY or IMAGE_GEN_API_KEY configured.")
    model = settings.image_gen_model or "gemini-2.5-flash-image"
    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseModalities": ["IMAGE"]},
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(endpoint, params={"key": api_key}, json=payload)
        resp.raise_for_status()
        data = resp.json()
    for cand in data.get("candidates", []):
        for part in cand.get("content", {}).get("parts", []):
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                mime = inline.get("mimeType") or inline.get("mime_type") or "image/png"
                return base64.b64decode(inline["data"]), mime, f"gemini:{model}"
    raise RuntimeError("Gemini response did not include an image payload (verify model & billing tier).")


async def _generate_huggingface(prompt: str) -> tuple[bytes, str, str]:
    settings = get_settings()
    token = settings.image_gen_api_key or settings.hf_token
    if not token:
        raise RuntimeError("No HF_TOKEN or IMAGE_GEN_API_KEY configured.")
    model = settings.image_gen_model or "black-forest-labs/FLUX.1-schnell"
    url = f"https://router.huggingface.co/hf-inference/models/{model}"
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            url,
            headers={"Authorization": f"Bearer {token}", "Accept": "image/png"},
            json={"inputs": prompt},
        )
        resp.raise_for_status()
        ctype = resp.headers.get("content-type", "image/png")
        if "image" not in ctype.lower() or len(resp.content) < 4096:
            raise RuntimeError("Hugging Face did not return a valid image.")
        return resp.content, ctype, f"huggingface:{model}"


async def _generate_openai(prompt: str) -> tuple[bytes, str, str]:
    settings = get_settings()
    key = settings.image_gen_api_key
    if not key:
        raise RuntimeError("No IMAGE_GEN_API_KEY configured for OpenAI.")
    model = settings.image_gen_model or "gpt-image-1"
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            "https://api.openai.com/v1/images/generations",
            headers={"Authorization": f"Bearer {key}"},
            json={"model": model, "prompt": prompt, "size": "1024x1536", "n": 1},
        )
        resp.raise_for_status()
        body = resp.json()
    b64 = body["data"][0].get("b64_json")
    if not b64:
        raise RuntimeError("OpenAI image response did not contain base64 image data.")
    return base64.b64decode(b64), "image/png", f"openai:{model}"


async def generate_fashion_image(prompt: str, force_regenerate: bool = False) -> ImageGenResult:
    """Generate (or serve cached) photorealistic full-body fashion image for the requested outfit."""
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
                note="Loaded from local prompt cache (0 extra AI credits used).",
                prompt_used=prompt,
            )

    seed = int(cache_id[:8], 16) % 999999
    if force_regenerate:
        import time
        seed = int(time.time()) % 999999

    try:
        if provider == "pollinations":
            try:
                img_bytes, ctype, used_label = await _generate_pollinations(prompt, seed)
                quality_note = (
                    "Generated via Pollinations authenticated endpoint."
                    if settings.pollinations_api_key
                    else "Generated via Pollinations free tier (zero cost). Free tier applies a small watermark and ~1 req/45s IP limit."
                )
            except Exception as poll_err:
                try:
                    # Automatic free zero-key fallback to AI Horde when Pollinations returns 503/402
                    img_bytes, ctype, used_label = await _generate_aihorde(prompt)
                    quality_note = (
                        f"Pollinations was busy ({poll_err}); automatically generated via free AI Horde fallback ({used_label}, zero cost, no watermark)."
                    )
                except Exception as horde_err:
                    raise RuntimeError(
                        f"Pollinations free image pool temporarily busy ({poll_err}); fallback unavailable ({horde_err}). Please retry in ~30s or configure HF_TOKEN / GEMINI_API_KEY."
                    ) from horde_err
        elif provider == "aihorde":
            img_bytes, ctype, used_label = await _generate_aihorde(prompt)
            quality_note = f"Generated via free AI Horde ({used_label}, zero cost)."
        elif provider == "gemini":
            img_bytes, ctype, used_label = await _generate_gemini(prompt)
            quality_note = f"Generated live via {used_label}."
        elif provider == "huggingface":
            img_bytes, ctype, used_label = await _generate_huggingface(prompt)
            quality_note = f"Generated live via {used_label}."
        elif provider == "openai":
            img_bytes, ctype, used_label = await _generate_openai(prompt)
            quality_note = f"Generated live via {used_label}."
        else:
            raise RuntimeError(f"Unsupported IMAGE_GEN_PROVIDER '{provider}'.")

        fname, url = _save_image_bytes(cache_id, img_bytes, ctype)
        return ImageGenResult(
            ok=True,
            image_url=url,
            filename=fname,
            provider=used_label,
            cached=False,
            note=quality_note,
            prompt_used=prompt,
        )
    except Exception as exc:
        return ImageGenResult(
            ok=False,
            image_url=None,
            filename=None,
            provider=provider,
            cached=False,
            note=f"Live image generation failed ({exc}). No fake placeholder image was substituted.",
            prompt_used=prompt,
            error=str(exc),
        )
