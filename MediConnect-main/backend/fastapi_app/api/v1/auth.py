"""
Authentication API Endpoints
Implements the authentication integration contract between FastAPI and Django.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from schemas.common import UserProfileResponse, TokenResponse, LoginRequest
from dependencies.auth import get_current_user
from shared.services.user_service import UserService
from shared.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication & Identity"])


@router.get("/me", response_model=UserProfileResponse, summary="Get Current Authenticated User")
async def get_my_profile(current_user: dict = Depends(get_current_user)):
    """
    Returns the authenticated user's basic profile and roles.
    Adheres to the unified authentication integration contract.
    """
    user_id = current_user.get("id")
    profile = UserService.get_user_by_id(user_id)
    if profile:
        if not profile.get("is_active", True):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account is inactive or deactivated.",
                headers={"WWW-Authenticate": "Bearer"}
            )
        return UserProfileResponse(
            id=profile["id"],
            username=profile["username"],
            email=profile["email"],
            phone=profile.get("phone"),
            is_active=profile["is_active"],
            is_verified=profile["is_verified"],
            roles=profile["roles"]
        )

    # Fallback to token claims if DB record is not directly reachable
    return UserProfileResponse(
        id=user_id,
        username=current_user.get("username", ""),
        email=f"{current_user.get('username', 'user')}@mediconnect.org",
        phone=None,
        is_active=True,
        is_verified=True,
        roles=current_user.get("roles", [])
    )


@router.post("/token", response_model=TokenResponse, summary="Generate Authentication Token")
async def login_for_access_token(credentials: LoginRequest):
    """
    Contract endpoint: Authenticates against the shared database and returns a signed Bearer token.
    Enables API consumers, Swagger UI, and telehealth microservices to authenticate seamlessly.
    """
    user_info = UserService.authenticate_credentials(credentials.username, credentials.password)
    if not user_info:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username/email or password.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    token = AuthService.generate_token(
        user_id=user_info["id"],
        username=user_info["username"],
        roles=user_info["roles"],
        expires_in_seconds=86400
    )

    profile = UserProfileResponse(
        id=user_info["id"],
        username=user_info["username"],
        email=user_info["email"],
        phone=user_info.get("phone"),
        is_active=user_info["is_active"],
        is_verified=user_info["is_verified"],
        roles=user_info["roles"]
    )

    return TokenResponse(
        token=token,
        token_type="Bearer",
        expires_in=86400,
        user=profile
    )
