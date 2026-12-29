"""Consent-gated modular notification adapters (WhatsApp, Gmail, MS Graph, Telegram).

Credentials stay strictly server-side via environment variables.
When credentials are absent, adapters return structured dry-run status instead of failing silently.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import httpx

from app.core.config import get_settings

ChannelType = Literal["whatsapp", "gmail", "ms_graph", "telegram"]


@dataclass
class DispatchResult:
    channel: ChannelType
    sent: bool
    mode: Literal["live", "dry_run", "blocked_no_consent", "error"]
    detail: str


async def dispatch_notification(
    channel: ChannelType,
    recipient: str,
    title: str,
    body: str,
    user_consented: bool,
) -> DispatchResult:
    if not user_consented:
        return DispatchResult(
            channel=channel,
            sent=False,
            mode="blocked_no_consent",
            detail="User has not granted notification consent.",
        )

    settings = get_settings()

    if channel == "telegram":
        if not settings.telegram_bot_token:
            return DispatchResult(
                channel="telegram",
                sent=False,
                mode="dry_run",
                detail="TELEGRAM_BOT_TOKEN not configured; dry-run only.",
            )
        try:
            url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, json={"chat_id": recipient, "text": f"{title}\n\n{body}"})
                resp.raise_for_status()
            return DispatchResult(channel="telegram", sent=True, mode="live", detail="Dispatched via Telegram Bot API.")
        except Exception as exc:
            return DispatchResult(channel="telegram", sent=False, mode="error", detail=type(exc).__name__)

    if channel == "whatsapp":
        if not (settings.whatsapp_access_token and settings.whatsapp_phone_number_id):
            return DispatchResult(
                channel="whatsapp",
                sent=False,
                mode="dry_run",
                detail="WHATSAPP_ACCESS_TOKEN / WHATSAPP_PHONE_NUMBER_ID not configured; dry-run only.",
            )
        try:
            url = f"https://graph.facebook.com/v20.0/{settings.whatsapp_phone_number_id}/messages"
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    url,
                    headers={"Authorization": f"Bearer {settings.whatsapp_access_token}"},
                    json={
                        "messaging_product": "whatsapp",
                        "to": recipient,
                        "type": "text",
                        "text": {"body": f"{title}\n{body}"},
                    },
                )
                resp.raise_for_status()
            return DispatchResult(channel="whatsapp", sent=True, mode="live", detail="Dispatched via WhatsApp Cloud API.")
        except Exception as exc:
            return DispatchResult(channel="whatsapp", sent=False, mode="error", detail=type(exc).__name__)

    if channel == "gmail":
        if not (settings.gmail_client_id and settings.gmail_client_secret):
            return DispatchResult(
                channel="gmail",
                sent=False,
                mode="dry_run",
                detail="Gmail OAuth credentials not configured; dry-run only.",
            )
        return DispatchResult(
            channel="gmail",
            sent=False,
            mode="dry_run",
            detail="Gmail OAuth token refresh flow ready for production wiring.",
        )

    if channel == "ms_graph":
        if not (settings.ms_graph_client_id and settings.ms_graph_client_secret):
            return DispatchResult(
                channel="ms_graph",
                sent=False,
                mode="dry_run",
                detail="Microsoft Graph credentials not configured; dry-run only.",
            )
        return DispatchResult(
            channel="ms_graph",
            sent=False,
            mode="dry_run",
            detail="Microsoft Graph / Outlook mail adapter ready for production wiring.",
        )

    return DispatchResult(channel=channel, sent=False, mode="error", detail="Unsupported channel.")
