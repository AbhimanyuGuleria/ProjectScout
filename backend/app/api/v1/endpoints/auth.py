"""Authentication and session endpoints."""

from fastapi import APIRouter, Depends, Request, Response, status

from app.api.deps import (
    ClientIpDep,
    CsrfAuthDep,
    CurrentAuthDep,
    DbSessionDep,
    DummyHashDep,
    PasswordHasherDep,
    SettingsDep,
    TokenDeliveryDep,
    enforce_allowed_origin,
)
from app.core.security import clear_auth_cookies, set_auth_cookies
from app.schemas.auth import (
    LoginRequest,
    MessageResponse,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    PasswordResetResponse,
    RegisterRequest,
    SessionInfo,
    SessionResponse,
    UserRead,
    VerifyEmailRequest,
    VerifyEmailResponse,
)
from app.services.auth import (
    confirm_password_reset,
    login_user,
    register_user,
    request_password_reset,
    revoke_session,
    verify_email_token,
)

router = APIRouter(prefix="/auth", tags=["auth"])

_OriginProtected = [Depends(enforce_allowed_origin)]
GENERIC_RESET_MESSAGE = (
    "If an account exists for that email, password reset instructions have been issued."
)
GENERIC_REGISTER_MESSAGE = (
    "Registration received. If this email is not already registered, "
    "an account has been created and you can sign in."
)


@router.post(
    "/register",
    response_model=MessageResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Request account registration",
    dependencies=_OriginProtected,
)
async def register(
    payload: RegisterRequest,
    db: DbSessionDep,
    settings: SettingsDep,
    client_ip: ClientIpDep,
    hasher: PasswordHasherDep,
    delivery: TokenDeliveryDep,
) -> MessageResponse:
    await register_user(
        db,
        email=str(payload.email),
        password=payload.password.get_secret_value(),
        settings=settings,
        client_ip=client_ip,
        hasher=hasher,
        delivery=delivery,
    )
    return MessageResponse(message=GENERIC_REGISTER_MESSAGE)


@router.post(
    "/login",
    response_model=SessionResponse,
    summary="Sign in and start a session",
    dependencies=_OriginProtected,
)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: DbSessionDep,
    settings: SettingsDep,
    client_ip: ClientIpDep,
    hasher: PasswordHasherDep,
    dummy_password_hash: DummyHashDep,
) -> SessionResponse:
    issued = await login_user(
        db,
        email=str(payload.email),
        password=payload.password.get_secret_value(),
        settings=settings,
        client_ip=client_ip,
        user_agent=request.headers.get("user-agent"),
        hasher=hasher,
        dummy_password_hash=dummy_password_hash,
    )
    set_auth_cookies(
        response,
        settings=settings,
        session_token=issued.session_token,
        csrf_token=issued.csrf_token,
    )
    return SessionResponse(
        user=UserRead.model_validate(issued.user),
        session=SessionInfo.model_validate(issued.auth_session),
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Revoke the current session",
)
async def logout(
    response: Response,
    db: DbSessionDep,
    auth: CsrfAuthDep,
    settings: SettingsDep,
) -> Response:
    await revoke_session(db, auth.auth_session)
    clear_auth_cookies(response, settings=settings)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get(
    "/session",
    response_model=SessionResponse,
    summary="Read the current authenticated session",
)
async def read_session(auth: CurrentAuthDep) -> SessionResponse:
    return SessionResponse(
        user=UserRead.model_validate(auth.user),
        session=SessionInfo.model_validate(auth.auth_session),
    )


@router.post(
    "/verify-email",
    response_model=VerifyEmailResponse,
    summary="Consume an email verification token",
    dependencies=_OriginProtected,
)
async def verify_email(
    payload: VerifyEmailRequest,
    db: DbSessionDep,
    settings: SettingsDep,
    client_ip: ClientIpDep,
) -> VerifyEmailResponse:
    verified_at = await verify_email_token(
        db,
        token=payload.token,
        settings=settings,
        client_ip=client_ip,
    )
    return VerifyEmailResponse(verified_at=verified_at)


@router.post(
    "/password-reset/request",
    response_model=MessageResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Request a password reset token",
    dependencies=_OriginProtected,
)
async def password_reset_request(
    payload: PasswordResetRequest,
    db: DbSessionDep,
    settings: SettingsDep,
    client_ip: ClientIpDep,
    delivery: TokenDeliveryDep,
) -> MessageResponse:
    await request_password_reset(
        db,
        email=str(payload.email),
        settings=settings,
        client_ip=client_ip,
        delivery=delivery,
    )
    return MessageResponse(message=GENERIC_RESET_MESSAGE)


@router.post(
    "/password-reset/confirm",
    response_model=PasswordResetResponse,
    summary="Set a new password with a reset token",
    dependencies=_OriginProtected,
)
async def password_reset_confirm(
    payload: PasswordResetConfirmRequest,
    db: DbSessionDep,
    settings: SettingsDep,
    client_ip: ClientIpDep,
    hasher: PasswordHasherDep,
) -> PasswordResetResponse:
    await confirm_password_reset(
        db,
        token=payload.token,
        new_password=payload.new_password.get_secret_value(),
        settings=settings,
        client_ip=client_ip,
        hasher=hasher,
    )
    return PasswordResetResponse()
