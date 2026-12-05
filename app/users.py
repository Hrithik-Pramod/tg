"""Dashboard accounts. Passwords are hashed with PBKDF2 (standard library, no extra dependency).

Roles:
  owner    everything, including users and the staff-group setting
  manager  everything except users / staff-group setting
  operator orders, support, clients (view), own shift; no rates/locations edits, exports or audit log
"""
import hashlib
import hmac
import secrets

from . import config, db

ROLES = ["owner", "manager", "operator"]


def hash_password(pw: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 200_000).hex()
    return f"pbkdf2${salt}${h}"


def verify_password(pw: str, stored: str) -> bool:
    try:
        _, salt, h = stored.split("$")
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(hash_password(pw, salt), stored)


def hash_code(code: str) -> str:
    return hmac.new(config.SECRET_KEY.encode(), code.encode(), hashlib.sha256).hexdigest()


def check_password(username: str, pw: str):
    u = db.q1("SELECT * FROM users WHERE username=? AND active=1", (username,))
    if u and verify_password(pw, u["pw_hash"]):
        return u
    return None


def create(username: str, pw: str, role: str, tg_id: int | None = None, operator_id: int | None = None):
    db.ex("INSERT INTO users(username,pw_hash,role,tg_id,operator_id,active,created_at) VALUES(?,?,?,?,?,1,?)",
          (username, hash_password(pw), role, tg_id, operator_id, db.now()))


def bootstrap():
    """First start: create the owner account from ADMIN_USERNAME / ADMIN_PASSWORD in .env.
    If the owner exists and .env has a different password, .env wins (so a forgotten password can be reset)."""
    u = db.q1("SELECT * FROM users WHERE username=?", (config.ADMIN_USERNAME,))
    if not u:
        create(config.ADMIN_USERNAME, config.ADMIN_PASSWORD, "owner")
    elif not verify_password(config.ADMIN_PASSWORD, u["pw_hash"]):
        db.ex("UPDATE users SET pw_hash=?, role='owner', active=1 WHERE id=?",
              (hash_password(config.ADMIN_PASSWORD), u["id"]))
