"""Demo password gate (P7, D-42): one shared password, a signed HTTP-only session cookie.

The password is stored only as a PBKDF2-SHA256 hash in a host secret (`DEMO_PASSWORD_HASH`), never
in the repo. Comparisons use `hmac.compare_digest` (constant time). Off in local mode.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time

ITERATIONS = 310_000
COOKIE = "stratejaiz_session"
SESSION_S = 12 * 3600


def hash_password(password: str, salt: bytes | None = None, iterations: int = ITERATIONS) -> str:
    """`pbkdf2_sha256$<iterations>$<salt hex>$<hash hex>` for the host secret."""
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Constant-time check of `password` against a stored hash; malformed hashes never match."""
    try:
        scheme, iterations, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    if scheme != "pbkdf2_sha256":
        return False
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt_hex), int(iterations)
    )
    return hmac.compare_digest(digest.hex(), digest_hex)


def make_session(secret: str, now: float | None = None) -> str:
    """Cookie value `<expiry>.<hmac>`; carries no user data."""
    expiry = int((now or time.time()) + SESSION_S)
    sig = hmac.new(secret.encode(), str(expiry).encode(), hashlib.sha256).hexdigest()
    return f"{expiry}.{sig}"


def valid_session(value: str | None, secret: str, now: float | None = None) -> bool:
    """True for an unexpired cookie signed with `secret`."""
    if not value or "." not in value:
        return False
    expiry, sig = value.split(".", 1)
    if not expiry.isdigit() or int(expiry) < (now or time.time()):
        return False
    good = hmac.new(secret.encode(), expiry.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, good)
