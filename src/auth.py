import os
import re
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from functools import wraps

import jwt
from flask import request, jsonify, redirect, url_for, g
from werkzeug.security import generate_password_hash, check_password_hash


JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRES_MINUTES = int(os.getenv("JWT_ACCESS_EXPIRES_MINUTES", "120"))
REFRESH_TOKEN_EXPIRES_DAYS = int(os.getenv("JWT_REFRESH_EXPIRES_DAYS", "7"))


def get_jwt_secret() -> str:
    """Return a consistent JWT signing secret from environment or deterministic fallback."""
    secret = os.getenv("JWT_SECRET_KEY") or os.getenv("SECRET_KEY")
    if secret:
        return secret
    seed = f"{os.getenv('DATABASE_URL', '')}:{os.getenv('PINECONE_API_KEY', '')}:medassist-jwt"
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    """Hash a plaintext password using Werkzeug PBKDF2/scrypt."""
    return generate_password_hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against its stored hash."""
    return check_password_hash(password_hash, password)


def validate_email(email: str) -> bool:
    """Validate basic email format."""
    if not email or len(email) > 254:
        return False
    pattern = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"
    return re.match(pattern, email.strip()) is not None


def validate_password_strength(password: str):
    """Validate password complexity and return (is_valid, message)."""
    if not password or len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if not re.search(r"[A-Za-z]", password):
        return False, "Password must contain at least one letter."
    if not re.search(r"\d", password):
        return False, "Password must contain at least one number."
    return True, ""


def create_access_token(user: dict) -> str:
    """Create a signed JWT access token for the given user record."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user["id"]),
        "email": user["email"],
        "name": user["full_name"],
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=ACCESS_TOKEN_EXPIRES_MINUTES),
    }
    return jwt.encode(payload, get_jwt_secret(), algorithm=JWT_ALGORITHM)


def create_refresh_token(user: dict) -> str:
    """Create a signed JWT refresh token for session renewal."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user["id"]),
        "type": "refresh",
        "jti": secrets.token_hex(16),
        "iat": now,
        "exp": now + timedelta(days=REFRESH_TOKEN_EXPIRES_DAYS),
    }
    return jwt.encode(payload, get_jwt_secret(), algorithm=JWT_ALGORITHM)


def decode_token(token: str, expected_type: str = "access") -> dict:
    """Decode and validate a JWT token, ensuring expected token type."""
    payload = jwt.decode(
        token,
        get_jwt_secret(),
        algorithms=[JWT_ALGORITHM],
    )
    if payload.get("type") != expected_type:
        raise jwt.InvalidTokenError("Invalid token type.")
    return payload


def extract_token_from_request(cookie_name: str = "access_token") -> str | None:
    """Extract JWT from Authorization Bearer header or HttpOnly cookie."""
    auth_header = request.headers.get("Authorization", "").strip()
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token
    cookie_token = request.cookies.get(cookie_name)
    if cookie_token:
        return cookie_token.strip()
    return None


def set_auth_cookies(response, access_token: str, refresh_token: str | None = None):
    """Attach HttpOnly JWT cookies to a Flask response."""
    secure_cookie = os.getenv("COOKIE_SECURE", "false").lower() == "true"
    response.set_cookie(
        "access_token",
        access_token,
        httponly=True,
        samesite="Lax",
        secure=secure_cookie,
        max_age=ACCESS_TOKEN_EXPIRES_MINUTES * 60,
        path="/",
    )
    if refresh_token:
        response.set_cookie(
            "refresh_token",
            refresh_token,
            httponly=True,
            samesite="Lax",
            secure=secure_cookie,
            max_age=REFRESH_TOKEN_EXPIRES_DAYS * 86400,
            path="/",
        )
    return response


def clear_auth_cookies(response):
    """Clear JWT cookies on logout."""
    response.delete_cookie("access_token", path="/")
    response.delete_cookie("refresh_token", path="/")
    return response


def generate_reset_code() -> str:
    """Generate a 6-digit numeric verification code for password reset."""
    return f"{secrets.randbelow(900000) + 100000}"


def hash_reset_code(code: str) -> str:
    """Hash a password reset code with SHA-256 before storing in DB."""
    return hashlib.sha256(code.strip().encode("utf-8")).hexdigest()


def get_optional_current_user():
    """Return decoded JWT user payload if a valid access token is present, else None."""
    token = extract_token_from_request("access_token")
    if not token:
        return None
    try:
        return decode_token(token, expected_type="access")
    except jwt.PyJWTError:
        return None


def jwt_required(view_func):
    """Protect Flask routes using JWT (supports both API JSON 401 and HTML login redirect)."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        token = extract_token_from_request("access_token")
        is_api = (
            request.path.startswith("/api/")
            or request.path in ("/chat", "/new_chat", "/conversations")
            or request.path.startswith("/conversation/")
            or request.headers.get("Authorization", "").startswith("Bearer ")
            or "application/json" in request.headers.get("Accept", "")
        )

        if not token:
            if is_api:
                return jsonify({"success": False, "error": "Authentication required."}), 401
            return redirect(url_for("login_page"))

        try:
            payload = decode_token(token, expected_type="access")
            g.current_user = {
                "id": payload["sub"],
                "email": payload.get("email", ""),
                "full_name": payload.get("name", ""),
            }
        except jwt.ExpiredSignatureError:
            if is_api:
                return jsonify({"success": False, "error": "Session expired. Please sign in again.", "code": "TOKEN_EXPIRED"}), 401
            return redirect(url_for("login_page"))
        except jwt.PyJWTError:
            if is_api:
                return jsonify({"success": False, "error": "Invalid authentication token."}), 401
            return redirect(url_for("login_page"))

        return view_func(*args, **kwargs)

    return wrapped
