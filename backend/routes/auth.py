import sys, os, hashlib
BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT    = os.path.dirname(BACKEND)
sys.path.insert(0, BACKEND)
sys.path.insert(0, ROOT)

from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from utils.database import (
    register_user, login_user, get_all_users, update_user,
    # Forgot-password token helpers
    create_reset_token, get_reset_token, use_reset_token,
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


class ResetPasswordRequest(BaseModel):
    token:        str
    new_password: str


@router.post("/register")
def register(req: RegisterRequest):
    if req.role not in ("user",):
        raise HTTPException(status_code=403,
                            detail="Cannot register with this role")
    # FIX: this was the THIRD password path with no length check at all —
    # neither /auth/update (fixed earlier) nor account creation itself
    # enforced anything. A brand-new account could be created with a
    # 1-character password. Same 8-character minimum as reset-password.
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
    Generates a 1-hour single-use reset token and emails a reset link.

    Always returns HTTP 200 with the same message regardless of whether the
    email is registered — this prevents email enumeration (an attacker should
    not be able to discover which emails are in the system by watching for
    different error responses).

    The actual sending is best-effort: if SMTP is not configured or the send
    fails, the endpoint still returns 200 but logs the issue server-side.
    """
    token = create_reset_token(req.email)
    if token:
        # Import here to avoid circular import at module load time
        from utils.email_service import send_password_reset_email
        sent = send_password_reset_email(req.email, token)
        if not sent:
            print(f"[AUTH] Reset token created for {req.email} "
                  f"but email delivery failed (SMTP not configured or send error). "
                  f"Token: {token}")
    return {
        "message": (
            "If that email address is registered, a password reset link "
            "has been sent. Please check your inbox (and spam folder)."
        )
    }


@router.post("/reset-password")
def reset_password(req: ResetPasswordRequest):
    """
    Validates the reset token and sets a new password.

    The token must exist, be unused, and not be expired (1-hour window).
    On success the token is permanently invalidated so it cannot be replayed.
    """
    if len(req.new_password) < 8:
        raise HTTPException(
            status_code=400,
            detail="Password must be at least 8 characters long."
        )

    new_hash = hashlib.sha256(req.new_password.encode()).hexdigest()
    success  = use_reset_token(req.token, new_hash)

    if not success:
        raise HTTPException(
            status_code=400,
            detail="This reset link is invalid or has expired. "
                   "Please request a new one."
        )

    return {"message": "Password reset successfully. You can now sign in with your new password."}


@router.get("/reset-password/validate")
def validate_reset_token(token: str):
    """
    Lightweight check used by the ResetPassword frontend page on load:
    returns 200 {valid: true} if the token is still usable, or 400 if not.
    Lets the page show an error immediately instead of only after the user
    fills in and submits the form.
    """
    data = get_reset_token(token)
    if not data:
        raise HTTPException(
            status_code=400,
            detail="This reset link is invalid or has expired. "
                   "Please request a new one."
        )
    return {"valid": True, "email": data["email"]}


@router.post("/admin/create")
def create_admin(req: RegisterRequest):
    user = register_user(req.name, req.email, req.password, role="admin")
    if not user:
        raise HTTPException(status_code=400, detail="Email already exists")
    return user


@router.get("/admin/users")
def list_users():
    return {"users": get_all_users()}