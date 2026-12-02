"""Re-encrypt every stored BYOK key under the primary master key.

Rotation: prepend a new key to LLM_KEY_ENCRYPTION_KEYS (comma-separated, first
encrypts, all decrypt), run this script, then drop the old key.

    cd backend && python -m scripts.rotate_llm_keys
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal  # noqa: E402
from app.models import UserLlmKey  # noqa: E402
from app.services.secret_store import reencrypt  # noqa: E402


def rotate_keys(db) -> tuple[int, int]:
    """Re-encrypt all rows. Returns (rotated, failed). Rows that cannot be decrypted are left untouched."""
    rotated = failed = 0
    for row in db.query(UserLlmKey).all():
        new = reencrypt(row.encrypted_key)
        if new is None:
            failed += 1
            continue
        row.encrypted_key = new
        rotated += 1
    db.commit()
    return rotated, failed


if __name__ == "__main__":
    session = SessionLocal()
    try:
        ok, bad = rotate_keys(session)
    finally:
        session.close()
    print(f"rotated={ok} failed={bad}")
    sys.exit(1 if bad else 0)
