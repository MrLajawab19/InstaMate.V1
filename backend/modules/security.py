"""
InstaMate — Security Module
AES-256 (Fernet) encryption / decryption for Instagram passwords
and session tokens. The encryption key lives in .env only.
"""
from __future__ import annotations

import os
from cryptography.fernet import Fernet, InvalidToken


def _get_cipher() -> Fernet:
    key = os.environ.get("ENCRYPTION_KEY", "").strip()
    if not key:
        raise RuntimeError("ENCRYPTION_KEY not set in .env")
    return Fernet(key.encode())


def encrypt(plain_text: str) -> bytes:
    """Encrypt a plain-text string → encrypted bytes."""
    return _get_cipher().encrypt(plain_text.encode("utf-8"))


def decrypt(encrypted_bytes: bytes) -> str:
    """Decrypt encrypted bytes → plain-text string. Raises ValueError on bad data."""
    try:
        return _get_cipher().decrypt(encrypted_bytes).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Decryption failed — key mismatch or corrupted data") from exc


def generate_key() -> str:
    """
    Generate a new Fernet key.
    Run once during setup:
        python -c "from backend.modules.security import generate_key; print(generate_key())"
    """
    return Fernet.generate_key().decode()
