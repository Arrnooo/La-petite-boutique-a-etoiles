"""Hachage des codes (scrypt) et sessions signées pour l'onglet Paramètres."""
import hashlib
import hmac
import secrets
import time


def hash_secret(secret: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(secret.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${dk.hex()}"


def verify_secret(secret: str, stored: str) -> bool:
    try:
        _, salt_hex, dk_hex = stored.split("$")
        dk = hashlib.scrypt(secret.encode(), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1)
    except ValueError:
        return False
    return hmac.compare_digest(dk.hex(), dk_hex)


def make_session(key: str, ttl_s: int, now_ts: float | None = None) -> str:
    exp = int((now_ts if now_ts is not None else time.time()) + ttl_s)
    sig = hmac.new(key.encode(), str(exp).encode(), hashlib.sha256).hexdigest()
    return f"{exp}.{sig}"


def session_valid(key: str, token: str | None, now_ts: float | None = None) -> bool:
    if not token or "." not in token:
        return False
    exp_s, sig = token.split(".", 1)
    expected = hmac.new(key.encode(), exp_s.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return False
    try:
        return int(exp_s) >= (now_ts if now_ts is not None else time.time())
    except ValueError:
        return False
