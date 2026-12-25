import base64
import hashlib
import hmac
import secrets

_ALGORITHM = "pbkdf2_sha256"
_ITERATIONS = 310_000
_DUMMY_SALT = b"dellivery-login-timing"


def hash_customer_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _ITERATIONS)
    return "$".join(
        (
            _ALGORITHM,
            str(_ITERATIONS),
            base64.urlsafe_b64encode(salt).decode("ascii"),
            base64.urlsafe_b64encode(digest).decode("ascii"),
        )
    )


def verify_customer_password(password: str, stored_hash: str | None) -> tuple[bool, bool]:
    """Return (valid, needs_rehash); legacy SHA-256 hashes are upgraded on login."""
    if not stored_hash or not stored_hash.startswith(f"{_ALGORITHM}$"):
        candidate = hashlib.sha256(password.encode("utf-8")).hexdigest()
        valid = hmac.compare_digest(candidate, stored_hash or "")
        hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), _DUMMY_SALT, _ITERATIONS)
        return valid, valid

    try:
        algorithm, iterations_text, salt_text, expected_text = stored_hash.split("$", 3)
        iterations = int(iterations_text)
        salt = base64.urlsafe_b64decode(salt_text.encode("ascii"))
        expected = base64.urlsafe_b64decode(expected_text.encode("ascii"))
        if algorithm != _ALGORITHM or iterations < 100_000 or iterations > 2_000_000:
            return False, False
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, iterations
        )
        return hmac.compare_digest(actual, expected), False
    except (ValueError, TypeError):
        return False, False
