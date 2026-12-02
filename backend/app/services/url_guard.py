"""Validation of user-supplied provider base URLs (SSRF protection)."""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse


def _bad_ip(ip: ipaddress._BaseAddress, allow_private: bool) -> bool:
    if ip.is_link_local or ip.is_unspecified or ip.is_multicast:
        return True
    if allow_private:
        return False
    return ip.is_private or ip.is_loopback or ip.is_reserved


def validate_base_url(provider: str, url: str, dev_mode: bool) -> str:
    """Return the normalized URL or raise ValueError with a user-safe message."""
    url = (url or "").strip().rstrip("/")
    if len(url) > 512:
        raise ValueError("base_url is too long")
    u = urlparse(url)
    if u.scheme not in ("https", "http") or not u.hostname:
        raise ValueError("base_url must be an absolute http(s) URL")
    if u.scheme == "http" and not dev_mode:
        raise ValueError("base_url must use https")
    if u.username or u.password:
        raise ValueError("base_url must not contain credentials")
    if dev_mode:
        return url
    host = u.hostname
    # A user-selected URL is untrusted regardless of provider. Internal Ollama
    # endpoints must come from operator-controlled config (OLLAMA_BASE_URL),
    # not from a BYOK key's base_url.
    if host.lower() in ("localhost", "localhost.localdomain"):
        raise ValueError("base_url host is not allowed")
    allow_private = False
    try:
        literal = ipaddress.ip_address(host)
        ips = [literal]
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, u.port or 443, proto=socket.IPPROTO_TCP)
        except OSError:
            raise ValueError("base_url host could not be resolved")
        ips = [ipaddress.ip_address(i[4][0].split("%")[0]) for i in infos]
    if not ips or any(_bad_ip(ip, allow_private) for ip in ips):
        raise ValueError("base_url host is not allowed")
    return url
