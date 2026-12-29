"""Authentication endpoints (register, login, me)."""

from __future__ import annotations

import hashlib
import json
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    enforce_rate_limit,
    get_current_user,
    hash_password,
    verify_password,
)
from app.db.database import get_conn
from app.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserSummary,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request) -> TokenResponse:
    enforce_rate_limit(request, scope="auth_register", limit_per_min=20)
    email = payload.email.lower().strip()
    now = _now_iso()
    user_id = str(uuid.uuid4())

    with get_conn() as conn:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )
        conn.execute(
            """INSERT INTO users (id, full_name, email, password_hash, role, created_at)
               VALUES (?, ?, ?, ?, 'customer', ?)""",
            (user_id, payload.full_name.strip(), email, hash_password(payload.password), now),
        )
        conn.execute(
            """INSERT INTO user_preferences (user_id, updated_at) VALUES (?, ?)""",
            (user_id, now),
        )
        conn.execute(
            """INSERT INTO notifications (id, user_id, channel, title, body, is_read, created_at)
               VALUES (?, ?, 'in_app', ?, ?, 0, ?)""",
            (
                str(uuid.uuid4()),
                user_id,
                "Welcome to FASHIONVERSE AI",
                "Complete your fashion profile for sharper AI styling and personalized outfit matches.",
                now,
            ),
        )
        conn.execute(
            """INSERT INTO audit_logs (id, actor_user_id, action, resource, details_json, created_at)
               VALUES (?, ?, 'user_registered', 'users', ?, ?)""",
            (str(uuid.uuid4()), user_id, json.dumps({"email": email}), now),
        )

    token = create_access_token(user_id=user_id, email=email, role="customer")
    return TokenResponse(
        access_token=token,
        user=UserSummary(
            id=user_id,
            full_name=payload.full_name.strip(),
            email=email,
            role="customer",
            created_at=now,
        ),
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request) -> TokenResponse:
    enforce_rate_limit(request, scope="auth_login", limit_per_min=30)
    email = payload.email.lower().strip()

    with get_conn() as conn:
        row = conn.execute(
            "SELECT id, full_name, email, password_hash, role, created_at FROM users WHERE email = ?",
            (email,),
        ).fetchone()

    if not row or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if payload.expected_role and row["role"] != payload.expected_role:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"This account belongs to the '{row['role']}' role, not '{payload.expected_role}'.",
        )

    now = _now_iso()
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO audit_logs (id, actor_user_id, action, resource, details_json, created_at)
               VALUES (?, ?, 'user_signed_in', 'users', ?, ?)""",
            (str(uuid.uuid4()), row["id"], json.dumps({"role": row["role"]}), now),
        )

    token = create_access_token(user_id=row["id"], email=row["email"], role=row["role"])
    return TokenResponse(
        access_token=token,
        user=UserSummary(
            id=row["id"],
            full_name=row["full_name"],
            email=row["email"],
            role=row["role"],
            created_at=row["created_at"],
        ),
    )


@router.get("/me", response_model=UserSummary)
def get_me(current_user: dict = Depends(get_current_user)) -> UserSummary:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id, full_name, email, role, created_at FROM users WHERE id = ?",
            (current_user["id"],),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return UserSummary(**dict(row))


@router.post("/forgot")
def forgot_password(payload: ForgotPasswordRequest, request: Request) -> dict:
    """Issue a hashed single-use recovery code expiring in 15 minutes (no fake email claims)."""
    enforce_rate_limit(request, scope="auth_forgot", limit_per_min=10)
    settings = get_settings()
    email = payload.email.lower().strip()
    now_dt = datetime.now(timezone.utc)
    expires_at = (now_dt + timedelta(minutes=15)).isoformat()
    raw_code = f"FV-{secrets.token_hex(4).upper()}"
    token_hash = hashlib.sha256(raw_code.encode("utf-8")).hexdigest()

    matched_user_id: str | None = None
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id, role FROM users WHERE email = ? AND role = ?",
            (email, payload.role),
        ).fetchone()
        if row:
            matched_user_id = row["id"]
            conn.execute(
                "UPDATE password_reset_tokens SET used = 1 WHERE user_id = ? AND used = 0",
                (matched_user_id,),
            )
            conn.execute(
                """INSERT INTO password_reset_tokens (id, user_id, token_hash, expires_at, used, created_at)
                   VALUES (?, ?, ?, ?, 0, ?)""",
                (str(uuid.uuid4()), matched_user_id, token_hash, expires_at, now_dt.isoformat()),
            )
            conn.execute(
                """INSERT INTO audit_logs (id, actor_user_id, action, resource, details_json, created_at)
                   VALUES (?, ?, 'password_reset_requested', 'password_reset_tokens', ?, ?)""",
                (str(uuid.uuid4()), matched_user_id, json.dumps({"role": payload.role}), now_dt.isoformat()),
            )

    response: dict = {
        "ok": True,
        "message": (
            "If a matching account exists, a one-time recovery code was issued (expires in 15 minutes). "
            "Outbound email delivery requires Gmail/Outlook credentials (Phase 8)."
        ),
    }
    if settings.app_env == "development" and matched_user_id:
        response["dev_recovery_code"] = raw_code
        response["expires_at"] = expires_at
    return response


@router.post("/reset")
def reset_password(payload: ResetPasswordRequest, request: Request) -> dict:
    """Validate single-use recovery code and update salted scrypt password hash."""
    enforce_rate_limit(request, scope="auth_reset", limit_per_min=10)
    email = payload.email.lower().strip()
    now_iso = _now_iso()
    code_hash = hashlib.sha256(payload.recovery_code.strip().upper().encode("utf-8")).hexdigest()

    with get_conn() as conn:
        user_row = conn.execute(
            "SELECT id FROM users WHERE email = ? AND role = ?",
            (email, payload.role),
        ).fetchone()
        if not user_row:
            raise HTTPException(status_code=400, detail="Invalid email, role, or recovery code.")

        tok = conn.execute(
            """SELECT id, expires_at FROM password_reset_tokens
               WHERE user_id = ? AND token_hash = ? AND used = 0
               ORDER BY created_at DESC LIMIT 1""",
            (user_row["id"], code_hash),
        ).fetchone()
        if not tok or tok["expires_at"] < now_iso:
            raise HTTPException(status_code=400, detail="Recovery code is invalid or expired.")

        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (hash_password(payload.new_password), user_row["id"]),
        )
        conn.execute("UPDATE password_reset_tokens SET used = 1 WHERE id = ?", (tok["id"],))
        conn.execute(
            """INSERT INTO audit_logs (id, actor_user_id, action, resource, details_json, created_at)
               VALUES (?, ?, 'password_reset_completed', 'users', '{}', ?)""",
            (str(uuid.uuid4()), user_row["id"], now_iso),
        )

    return {"ok": True, "message": "Password reset successfully. Sign in with your new password."}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    current_user: dict = Depends(get_current_user),
) -> dict:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT password_hash FROM users WHERE id = ?",
            (current_user["id"],),
        ).fetchone()
        if not row or not verify_password(payload.current_password, row["password_hash"]):
            raise HTTPException(status_code=400, detail="Current password is incorrect.")
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (hash_password(payload.new_password), current_user["id"]),
        )
        conn.execute(
            """INSERT INTO audit_logs (id, actor_user_id, action, resource, details_json, created_at)
               VALUES (?, ?, 'password_changed', 'users', '{}', ?)""",
            (str(uuid.uuid4()), current_user["id"], _now_iso()),
        )
    return {"ok": True, "message": "Password updated successfully."}
