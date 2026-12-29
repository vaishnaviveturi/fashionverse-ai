"""SSRF protection guards for external product URL validation & fetching."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse


class UnsafeURLError(ValueError):
    """Raised when a user-supplied URL fails SSRF safety checks."""


BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata.internal",
    "0.0.0.0",
}


def _is_forbidden_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_public_https_url(raw_url: str, resolve_dns: bool = True) -> str:
    """Validate that raw_url is a public HTTPS URL with no private/metadata IP target."""
    if not raw_url or not isinstance(raw_url, str):
        raise UnsafeURLError("URL must be a non-empty string.")

    cleaned = raw_url.strip()
    if len(cleaned) > 2048:
        raise UnsafeURLError("URL exceeds maximum allowed length (2048 characters).")

    parsed = urlparse(cleaned)
    if parsed.scheme.lower() != "https":
        raise UnsafeURLError("Only HTTPS product URLs are permitted for security reasons.")
    if not parsed.hostname:
        raise UnsafeURLError("URL must include a valid hostname.")
    if parsed.username or parsed.password:
        raise UnsafeURLError("URLs with embedded credentials are not permitted.")

    hostname = parsed.hostname.lower().rstrip(".")
    if hostname in BLOCKED_HOSTNAMES or hostname.endswith(".local") or hostname.endswith(".internal"):
        raise UnsafeURLError("Local or internal hostnames are not permitted.")

    # Direct IP literal check
    parsed_ip = None
    try:
        parsed_ip = ipaddress.ip_address(hostname)
    except ValueError:
        parsed_ip = None
    if parsed_ip is not None and _is_forbidden_ip(str(parsed_ip)):
        raise UnsafeURLError("Private, loopback, or reserved IP addresses are not permitted.")

    if parsed.port not in (None, 443):
        raise UnsafeURLError("Only standard HTTPS port 443 is permitted.")

    if resolve_dns:
        try:
            addr_infos = socket.getaddrinfo(hostname, 443, proto=socket.IPPROTO_TCP)
        except socket.gaierror as exc:
            raise UnsafeURLError(f"Could not resolve hostname '{hostname}'.") from exc
        if not addr_infos:
            raise UnsafeURLError(f"Hostname '{hostname}' did not resolve to any address.")
        for info in addr_infos:
            resolved_ip = info[4][0]
            if _is_forbidden_ip(resolved_ip):
                raise UnsafeURLError("Resolved IP belongs to a restricted private or internal range.")

    return cleaned
