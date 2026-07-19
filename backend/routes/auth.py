import sys, os, hashlib
BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT    = os.path.dirname(BACKEND)
sys.path.insert(0, BACKEND)
sys.path.insert(0, ROOT)

from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from utils.database import (
    register_user, login_user, get_all_users, update_user,
    # Forgot-password TAC helpers
    create_reset_tac, validate_reset_tac, use_reset_tac,
)

router = APIRouter()


class RegisterRequest(BaseModel):
    name:     str
    email:    str
    password: str
    role:     str = "user"


class LoginRequest(BaseModel):
    email:    str
    password: str


class UpdateProfileRequest(BaseModel):
    user_id:          str
    name:             Optional[str] = None
    email:            Optional[str] = None
    current_password: Optional[str] = None
    new_password:     Optional[str] = None


class ForgotPasswordRequest(BaseModel):
    email: str


# Carries the user's email plus a 6-digit TAC (read from the reset email
# and typed in manually), rather than a token embedded in a link — see
# database.py's create_reset_tac for why email+code together are required.
class ResetPasswordRequest(BaseModel):
    email:        str
    tac:          str = Field(..., min_length=6, max_length=6)
    new_password: str


# The TAC flow has no link to embed a token in — the user navigates to
# this page directly and types both fields in by hand — so this takes
# email+tac as an explicit request body.
class ValidateTacRequest(BaseModel):
    email: str
    tac:   str = Field(..., min_length=6, max_length=6)


@router.post("/register")
def register(req: RegisterRequest):
    if req.role not in ("user",):
        raise HTTPException(status_code=403,
                            detail="Cannot register with this role")
    # Same 8-character minimum enforced at reset-password and update.
    if len(req.password) < 8:
        raise HTTPException(status_code=400,
                            detail="Password must be at least 8 characters long.")
    user = register_user(req.name, req.email, req.password, role="user")
    if not user:
        raise HTTPException(status_code=400, detail="Email already exists")
    return user


@router.post("/login")
def login(req: LoginRequest):
    user = login_user(req.email, req.password)
    if not user:
        raise HTTPException(status_code=401,
                            detail="Invalid email or password")
    if user == "db_error":
        raise HTTPException(status_code=500,
                            detail="A server error occurred. Please try again.")
    return user


@router.put("/update")
def update_profile_route(req: UpdateProfileRequest):
    result = update_user(
        user_id=req.user_id,
        name=req.name,
        email=req.email,
        current_password=req.current_password,
        new_password=req.new_password
    )
    if result == "wrong_password":
        raise HTTPException(status_code=400,
                            detail="Current password is incorrect")
    if result == "password_too_short":
        raise HTTPException(status_code=400,
                            detail="New password must be at least 8 characters long.")
    if result == "email_taken":
        raise HTTPException(status_code=400,
                            detail="Email already in use by another account")
    if result == "db_error":
        raise HTTPException(status_code=500,
                            detail="A server error occurred. Please try again.")
    if not result:
        raise HTTPException(status_code=404, detail="User not found")
    return result


@router.post("/forgot-password")
def forgot_password(req: ForgotPasswordRequest):
    """
    Generates a 1-hour single-use 6-digit TAC and emails it to the user.

    A TAC read from the email and typed in manually works regardless of
    whether the app is publicly deployed, unlike a clickable reset link.

    Always returns HTTP 200 with the same message regardless of whether the
    email is registered — this prevents email enumeration (an attacker should
    not be able to discover which emails are in the system by watching for
    different error responses).

    The actual sending is best-effort: if SMTP is not configured or the send
    fails, the endpoint still returns 200 but logs the issue server-side.
    """
    tac = create_reset_tac(req.email)
    if tac:
        # Import here to avoid circular import at module load time
        from utils.email_service import send_password_reset_tac_email
        sent = send_password_reset_tac_email(req.email, tac)
        if not sent:
            print(f"[AUTH] Reset TAC created for {req.email} "
                  f"but email delivery failed (SMTP not configured or send error). "
                  f"TAC: {tac}")
    return {
        "message": (
            "If that email address is registered, a password reset code "
            "has been sent. Please check your inbox (and spam folder)."
        )
    }


@router.post("/reset-password")
def reset_password(req: ResetPasswordRequest):
    """
    Validates the (email, TAC) pair and sets a new password.

    The pair must exist together, be unused, and not be expired (1-hour
    window). On success the TAC is permanently invalidated so it cannot be
    replayed.
    """
    if len(req.new_password) < 8:
        raise HTTPException(
            status_code=400,
            detail="Password must be at least 8 characters long."
        )

    new_hash = hashlib.sha256(req.new_password.encode()).hexdigest()
    success  = use_reset_tac(req.email, req.tac, new_hash)

    if not success:
        raise HTTPException(
            status_code=400,
            detail="This code is invalid or has expired. "
                   "Please request a new one."
        )

    return {"message": "Password reset successfully. You can now sign in with your new password."}


@router.post("/reset-password/validate")
def validate_reset_tac_route(req: ValidateTacRequest):
    """
    Lightweight check the ResetPassword frontend page calls after the user
    types in their email + code, before revealing the new-password fields —
    lets the page confirm the code is valid without spending its one
    allowed use (validate_reset_tac doesn't consume the code; only
    /reset-password itself does, via use_reset_tac).
    """
    valid = validate_reset_tac(req.email, req.tac)
    if not valid:
        raise HTTPException(
            status_code=400,
            detail="This code is invalid or has expired. "
                   "Please request a new one."
        )
    return {"valid": True, "email": req.email}


@router.post("/admin/create")
def create_admin(req: RegisterRequest):
    user = register_user(req.name, req.email, req.password, role="admin")
    if not user:
        raise HTTPException(status_code=400, detail="Email already exists")
    return user


@router.get("/admin/users")
def list_users():
    return {"users": get_all_users()}