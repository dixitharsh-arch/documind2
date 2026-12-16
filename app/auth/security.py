import hashlib
import hmac
import os
import secrets
import time

import jwt

# Set JWT_SECRET in .env so logins survive a restart. Without it, a random
# secret is made on each start and everyone has to log in again.
SECRET = os.getenv("JWT_SECRET") or secrets.token_hex(32)
ALGORITHM = "HS256"
TOKEN_SECONDS = 8 * 3600


def hash_password(password):
    """Salted scrypt hash, stored as 'salt:hash' in hex."""
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}:{digest.hex()}"


def verify_password(password, stored):
    salt, expected = stored.split(":")
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return hmac.compare_digest(digest.hex(), expected)


def create_token(user_id):
    payload = {"sub": str(user_id), "exp": int(time.time()) + TOKEN_SECONDS}
    return jwt.encode(payload, SECRET, algorithm=ALGORITHM)


def read_token(token):
    """Return the user id inside a valid token, otherwise None."""
    try:
        return int(jwt.decode(token, SECRET, algorithms=[ALGORITHM])["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None