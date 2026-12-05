from __future__ import annotations
import hashlib
import hmac

def sign_payload(payload: bytes, secret: str) -> str:
    """Prototype-only HMAC. This is NOT Stripe's timestamped signature format."""
    return hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()

def verify_payload(payload: bytes, supplied: str, secret: str) -> bool:
    expected = sign_payload(payload, secret)
    return bool(supplied) and hmac.compare_digest(expected, supplied)
