"""Encryption-at-rest for user-supplied API keys, plus secret redaction helpers.

Master key(s) come from LLM_KEY_ENCRYPTION_KEYS (comma-separated Fernet keys).
The FIRST key encrypts; ALL keys decrypt, so rotation = prepend a new key, run
scripts/rotate_llm_keys.py, then drop the old key.

In dev_mode with no key configured a stable dev key is derived (with a warning).
Outside dev_mode, storing keys is refused (EncryptionNotConfigured -> HTTP 503).
"""
from __future__ import annotations

import base64
import hashlib
import logging
import os
import re
import threading

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

_logger = logging.getLogger(__name__)


class EncryptionNotConfigured(RuntimeError):
    pass


def _dev_mode() -> bool:
    from app.config import get_settings
    return bool(get_settings().dev_mode)


def _configured_keys() -> list[str]:
    raw = os.environ.get("LLM_KEY_ENCRYPTION_KEYS", "")
    return [k.strip() for k in raw.split(",") if k.strip()]


def _dev_key() -> str:
    from app.config import get_settings
    seed = ("archmind-dev-llm-key:" + get_settings().dev_jwt_secret).encode()
    return base64.urlsafe_b64encode(hashlib.sha256(seed).digest()).decode()


_warned = False


def _fernet() -> MultiFernet:
    global _warned
    keys = _configured_keys()
    if not keys:
        if not _dev_mode():
            raise EncryptionNotConfigured("LLM_KEY_ENCRYPTION_KEYS is not configured")
        if not _warned:
            _logger.warning("LLM_KEY_ENCRYPTION_KEYS not set; using an insecure derived dev key (dev_mode only)")
            _warned = True
        keys = [_dev_key()]
    try:
        return MultiFernet([Fernet(k.encode()) for k in keys])
    except Exception as e:  # malformed key material
        raise EncryptionNotConfigured("LLM_KEY_ENCRYPTION_KEYS is invalid") from e


def encryption_available() -> bool:
    try:
        _fernet()
        return True
    except EncryptionNotConfigured:
        return False


def encrypt_secret(plaintext: str) -> str:
    register_secret(plaintext)
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt_secret(token: str) -> str | None:
    try:
        value = _fernet().decrypt(token.encode()).decode()
    except (InvalidToken, ValueError):
        return None
    register_secret(value)
    return value


def reencrypt(token: str) -> str | None:
    """Re-encrypt a token under the primary key (None if undecryptable)."""
    try:
        return _fernet().rotate(token.encode()).decode()
    except (InvalidToken, ValueError):
        return None


def generate_master_key() -> str:
    return Fernet.generate_key().decode()


# ── Redaction ────────────────────────────────────────────────────────────────

_known: dict[str, None] = {}
_lock = threading.Lock()
_MAX_KNOWN = 2000

_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_\-]{12,}"),
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),
    re.compile(r"gsk_[A-Za-z0-9]{16,}"),
    re.compile(r"nvapi-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"hf_[A-Za-z0-9]{16,}"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-~+/=]{8,}"),
    re.compile(r"(?i)([?&](?:api_?)?key=)[^&\s\"']+"),
    re.compile(r"(?i)(x-api-key['\"]?\s*[:=]\s*['\"]?)[^\s'\",]+"),
]


def register_secret(value: str | None) -> None:
    if not value or len(value) < 6:
        return
    with _lock:
        _known.pop(value, None)
        _known[value] = None
        while len(_known) > _MAX_KNOWN:
            _known.pop(next(iter(_known)))


def redact(text: str, extra: list[str] | None = None) -> str:
    if not isinstance(text, str) or not text:
        return text
    for s in list(_known) + list(extra or []):
        if s and len(s) >= 6 and s in text:
            text = text.replace(s, "[redacted]")
    for pat in _PATTERNS:
        if pat.groups:
            text = pat.sub(lambda m: m.group(1) + "[redacted]", text)
        else:
            text = pat.sub("[redacted]", text)
    return text


def _redact_obj(v):
    if isinstance(v, str):
        return redact(v)
    if isinstance(v, tuple):
        return tuple(_redact_obj(x) for x in v)
    if isinstance(v, dict):
        return {k: _redact_obj(x) for k, x in v.items()}
    return v


_installed = False


def install_log_redaction() -> None:
    """Redact secrets from every log record at creation (msg, args, extras)."""
    global _installed
    if _installed:
        return
    _installed = True
    orig = logging.Logger.makeRecord

    def make_record(self, *a, **kw):
        rv = orig(self, *a, **kw)
        try:
            for k, v in list(rv.__dict__.items()):
                if k in ("msg", "args") or isinstance(v, str):
                    rv.__dict__[k] = _redact_obj(v)
            if rv.exc_info and rv.exc_info[1] is not None:
                rv.exc_text = None
                import traceback
                rv.exc_text = redact("".join(traceback.format_exception(*rv.exc_info)))
                rv.exc_info = None
        except Exception:
            pass
        return rv

    logging.Logger.makeRecord = make_record  # type: ignore[assignment]


install_log_redaction()
