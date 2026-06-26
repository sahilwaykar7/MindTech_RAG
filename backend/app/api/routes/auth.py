"""Authentication and account usage endpoints."""

from fastapi import APIRouter, Depends, Header, HTTPException, status

from app.api.deps import get_account_store, get_current_user
from app.models.schemas import (
    AuthResponse,
    ChatTokenUsage,
    LoginRequest,
    SignupRequest,
    UsageSummaryResponse,
    UserInfo,
)
from app.services.account_store import AccountStore, AuthSession, AuthUser

router = APIRouter(prefix="/auth", tags=["auth"])


def _user_info(user: AuthUser) -> UserInfo:
    return UserInfo(
        id=user.id,
        name=user.name,
        email=user.email,
        created_at=user.created_at,
    )


def _auth_response(session: AuthSession) -> AuthResponse:
    return AuthResponse(
        token=session.token,
        user=_user_info(session.user),
    )


def _token_usage(input_tokens: int, output_tokens: int, total_tokens: int) -> ChatTokenUsage:
    return ChatTokenUsage(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=total_tokens,
    )


@router.post("/signup", response_model=AuthResponse)
def signup(
    request: SignupRequest,
    accounts: AccountStore = Depends(get_account_store),
) -> AuthResponse:
    """Create a local account and return a bearer token."""
    try:
        session = accounts.create_user(
            name=request.name,
            email=request.email,
            password=request.password,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    return _auth_response(session)


@router.post("/login", response_model=AuthResponse)
def login(
    request: LoginRequest,
    accounts: AccountStore = Depends(get_account_store),
) -> AuthResponse:
    """Authenticate and return a bearer token."""
    try:
        session = accounts.authenticate(
            email=request.email,
            password=request.password,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    return _auth_response(session)


@router.get("/me", response_model=UserInfo)
def me(user: AuthUser = Depends(get_current_user)) -> UserInfo:
    """Return the current authenticated user."""
    return _user_info(user)


@router.post("/logout", status_code=204)
def logout(
    authorization: str | None = Header(default=None),
    accounts: AccountStore = Depends(get_account_store),
) -> None:
    """Delete the current auth session token."""
    if authorization and authorization.lower().startswith("bearer "):
        accounts.delete_session(authorization.split(" ", 1)[1].strip())


@router.get("/usage", response_model=UsageSummaryResponse)
def usage_summary(
    user: AuthUser = Depends(get_current_user),
    accounts: AccountStore = Depends(get_account_store),
) -> UsageSummaryResponse:
    """Return token usage totals for the current user."""
    usage = accounts.usage_summary(user.id)
    return UsageSummaryResponse(
        today=_token_usage(
            input_tokens=usage.today.input_tokens,
            output_tokens=usage.today.output_tokens,
            total_tokens=usage.today.total_tokens,
        ),
        monthly=_token_usage(
            input_tokens=usage.monthly.input_tokens,
            output_tokens=usage.monthly.output_tokens,
            total_tokens=usage.monthly.total_tokens,
        ),
        lifetime=_token_usage(
            input_tokens=usage.lifetime.input_tokens,
            output_tokens=usage.lifetime.output_tokens,
            total_tokens=usage.lifetime.total_tokens,
        ),
    )
