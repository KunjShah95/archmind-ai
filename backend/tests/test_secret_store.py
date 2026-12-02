"""Encryption roundtrip, rotation, redaction."""
import logging

import pytest
from cryptography.fernet import Fernet

from app.config import get_settings
from app.services import secret_store as ss

# Built from fragments so secret scanners do not mistake test fixtures for real credentials.
SECRET = "sk-" + "test-SUPERSECRETVALUE1234567890"


@pytest.fixture
def master(monkeypatch):
    k = Fernet.generate_key().decode()
    monkeypatch.setenv("LLM_KEY_ENCRYPTION_KEYS", k)
    return k


def test_roundtrip(master):
    tok = ss.encrypt_secret(SECRET)
    assert SECRET not in tok
    assert ss.decrypt_secret(tok) == SECRET


def test_rotation_with_two_keys(monkeypatch):
    old, new = Fernet.generate_key().decode(), Fernet.generate_key().decode()
    monkeypatch.setenv("LLM_KEY_ENCRYPTION_KEYS", old)
    tok_old = ss.encrypt_secret(SECRET)
    monkeypatch.setenv("LLM_KEY_ENCRYPTION_KEYS", f"{new},{old}")
    assert ss.decrypt_secret(tok_old) == SECRET           # old still decrypts
    rotated = ss.reencrypt(tok_old)
    assert rotated and rotated != tok_old
    monkeypatch.setenv("LLM_KEY_ENCRYPTION_KEYS", new)    # old key dropped
    assert ss.decrypt_secret(rotated) == SECRET
    assert ss.decrypt_secret(tok_old) is None


def test_rotate_script_reencrypts_rows(db, auth_user, monkeypatch):
    from app.models import UserLlmKey
    from scripts.rotate_llm_keys import rotate_keys
    profile, _, _ = auth_user
    old, new = Fernet.generate_key().decode(), Fernet.generate_key().decode()
    monkeypatch.setenv("LLM_KEY_ENCRYPTION_KEYS", old)
    db.add(UserLlmKey(user_id=profile.id, provider="openai", encrypted_key=ss.encrypt_secret(SECRET),
                      key_hint="7890"))
    db.add(UserLlmKey(user_id=profile.id, provider="groq", encrypted_key="garbage", key_hint="xxxx"))
    db.commit()
    monkeypatch.setenv("LLM_KEY_ENCRYPTION_KEYS", f"{new},{old}")
    assert rotate_keys(db) == (1, 1)
    monkeypatch.setenv("LLM_KEY_ENCRYPTION_KEYS", new)
    row = db.query(UserLlmKey).filter_by(provider="openai").one()
    assert ss.decrypt_secret(row.encrypted_key) == SECRET


def test_refuses_without_master_key_outside_dev(monkeypatch):
    monkeypatch.delenv("LLM_KEY_ENCRYPTION_KEYS", raising=False)
    monkeypatch.setattr(get_settings(), "dev_mode", False)
    with pytest.raises(ss.EncryptionNotConfigured):
        ss.encrypt_secret(SECRET)


def test_dev_mode_derives_stable_key(monkeypatch):
    monkeypatch.delenv("LLM_KEY_ENCRYPTION_KEYS", raising=False)
    monkeypatch.setattr(get_settings(), "dev_mode", True)
    assert ss.decrypt_secret(ss.encrypt_secret(SECRET)) == SECRET


def test_invalid_master_key_is_not_configured(monkeypatch):
    monkeypatch.setenv("LLM_KEY_ENCRYPTION_KEYS", "not-a-fernet-key")
    assert not ss.encryption_available()


def test_redact_registered_and_patterns():
    ss.register_secret("customformat-secret-value")
    # Assemble credential-looking strings at runtime: never commit a literal that
    # secret scanners (or humans) could mistake for a live token.
    bearer = "Bearer " + "abcd" + "efghijklmnop"
    query_key = "?key=" + "AIza" + "Sy" + "AAAAAAAAAAAAAAAAAAAAAAAAAA"
    out = ss.redact(f"boom customformat-secret-value and {bearer} and {query_key}")
    assert "customformat-secret-value" not in out and "abcdefghijklmnop" not in out
    assert "AIzaSyAAAA" not in out


def test_log_records_are_redacted(caplog, master):
    ss.encrypt_secret(SECRET)
    lg = logging.getLogger("some.module")
    with caplog.at_level(logging.INFO):
        lg.warning("failed with %s", SECRET)
        lg.warning("x", extra={"error": f"url?key={SECRET}"})
        try:
            raise RuntimeError(f"bad {SECRET}")
        except RuntimeError:
            lg.exception("crashed")
    text = caplog.text + "".join(str(r.__dict__) for r in caplog.records)
    assert SECRET not in text
    assert "[redacted]" in text
