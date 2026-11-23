"""
Authentication API Endpoints
Handles user login, token issuance, authenticated profile retrieval, and patient registration.
"""

from typing import Dict, Any
from fastapi import APIRouter, HTTPException, status, Depends

from ...schemas import (
    LoginRequest,
    TokenResponse,
    UserProfileResponse,
    UserRegisterRequest,
)
from ...services.auth_service import AuthService
from ...services.user_service import UserService
from ...config import settings
from ..dependencies import get_current_user

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/token",
    response_model=TokenResponse,
    summary="User login and token generation",
    description="Authenticates credentials (username or email with password) and returns a signed HMAC-SHA256 token."
)
def login(request: LoginRequest):
    """Authenticates credentials and issues signed token."""
    user = UserService.authenticate_credentials(request.username, request.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = AuthService.generate_token(
        user_id=user["id"],
        username=user["username"],
        roles=user["roles"],
        secret_key=settings.SECRET_KEY,
        expires_in_seconds=settings.TOKEN_EXPIRATION_SECONDS,
    )

    return TokenResponse(
        token=token,
        token_type="Bearer",
        expires_in=settings.TOKEN_EXPIRATION_SECONDS,
        user=UserProfileResponse(
            id=user["id"],
            username=user["username"],
            email=user["email"],
            phone=user.get("phone"),
            is_active=user["is_active"],
            is_verified=user["is_verified"],
            roles=user["roles"],
        ),
    )


@router.get(
    "/me",
    response_model=UserProfileResponse,
    summary="Get current user profile",
    description="Returns the profile and role assignments of the currently authenticated user."
)
def get_me(current_user: Dict[str, Any] = Depends(get_current_user)):
    """Returns profile of current user verified from token."""
    return UserProfileResponse(
        id=current_user["id"],
        username=current_user["username"],
        email=current_user["email"],
        phone=current_user.get("phone"),
        is_active=current_user["is_active"],
        is_verified=current_user["is_verified"],
        roles=current_user["roles"],
    )


@router.post(
    "/register",
    response_model=UserProfileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Self-service patient registration",
    description="Registers a new patient user account in the users and user_roles tables."
)
def register_patient(request: UserRegisterRequest):
    """Self-service registration endpoint for new patients."""
    try:
        user = UserService.register_patient_user(
            username=request.username,
            email=request.email,
            password=request.password,
            phone=request.phone,
        )
        return UserProfileResponse(
            id=user["id"],
            username=user["username"],
            email=user["email"],
            phone=user.get("phone"),
            is_active=user["is_active"],
            is_verified=user["is_verified"],
            roles=user["roles"],
        )
    except ValueError as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(err),
        )
