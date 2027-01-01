"""Authentication and session endpoints."""

import json
import secrets

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select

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
from app.core.errors import AppError
from app.core.security import (
    SESSION_COOKIE_NAME,
    clear_auth_cookies,
    hash_token,
    set_auth_cookies,
)
from app.models.identity import AuthSession
from app.schemas.auth import (
    AuthProvidersRead,
    LoginRequest,
    MessageResponse,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    PasswordResetResponse,
    RegisterRequest,
    SessionInfo,
    SessionResponse,
    UpdateUsernameRequest,
    UsernameAvailabilityRead,
    UserRead,
    VerifyEmailRequest,
    VerifyEmailResponse,
    _normalize_username,
)
from app.services.auth import (
    build_google_authorization_url,
    build_pkce_pair,
    check_username_availability,
    confirm_password_reset,
    google_oauth_enabled,
    login_user,
    login_with_google_code,
    register_user,
    request_password_reset,
    revoke_session,
    safe_oauth_next_path,
    update_username,
    verify_email_token,
)

router = APIRouter(prefix="/auth", tags=["auth"])
_GOOGLE_STATE_COOKIE = "projectscout_oauth_state"

_OriginProtected = [Depends(enforce_allowed_origin)]
GENERIC_RESET_MESSAGE = (
    "If an account exists for that email, password reset instructions have been issued."
)
GENERIC_REGISTER_MESSAGE = (
    "Registration received. If this email is not already registered, "
    "an account has been created and you can sign in."
)


@router.get(
    "/providers",
    response_model=AuthProvidersRead,
    summary="List enabled sign-in methods",
)
async def read_auth_providers(settings: SettingsDep) -> AuthProvidersRead:
    return AuthProvidersRead(
        google_enabled=google_oauth_enabled(settings),
        username_login_enabled=True,
    )


@router.get(
    "/username-availability",
    response_model=UsernameAvailabilityRead,
    summary="Check whether a username is available in the database",
)
async def read_username_availability(
    request: Request,
    db: DbSessionDep,
    username: str = Query(min_length=1, max_length=64),
) -> UsernameAvailabilityRead:
    try:
        normalized = _normalize_username(username)
    except ValueError as exc:
        return UsernameAvailabilityRead(
            username=username.strip().lower(),
            available=False,
            message=str(exc),
        )

    exclude_user_id = None
    session_token = request.cookies.get(SESSION_COOKIE_NAME)
    if session_token:
        auth_session = await db.scalar(
            select(AuthSession).where(
                AuthSession.token_hash == hash_token(session_token),
                AuthSession.revoked_at.is_(None),
            )
        )
        if auth_session is not None:
            exclude_user_id = auth_session.user_id

    clean, available, message = await check_username_availability(
        db,
        username=normalized,
        exclude_user_id=exclude_user_id,
    )
    return UsernameAvailabilityRead(
        username=clean,
        available=available,
        message=message,
    )


@router.patch(
    "/username",
    response_model=UserRead,
    summary="Set or update the signed-in user's username",
)
async def patch_username(
    payload: UpdateUsernameRequest,
    auth: CsrfAuthDep,
    db: DbSessionDep,
) -> UserRead:
    updated = await update_username(db, user=auth.user, username=payload.username)
    return UserRead.model_validate(updated)


@router.get(
    "/google/start",
    summary="Redirect to Google OAuth 2.0 sign-in",
)
async def google_oauth_start(
    settings: SettingsDep,
    next: str = "/workspace",
) -> RedirectResponse:
    if not google_oauth_enabled(settings):
        raise AppError(
            code="GOOGLE_OAUTH_DISABLED",
            message="Google sign-in is not configured on this server yet.",
            status_code=503,
        )
    state = secrets.token_urlsafe(32)
    code_verifier, code_challenge = build_pkce_pair()
    safe_next = safe_oauth_next_path(next)
    authorize_url = build_google_authorization_url(
        settings,
        state=state,
        code_challenge=code_challenge,
    )
    redirect = RedirectResponse(url=authorize_url, status_code=status.HTTP_302_FOUND)
    redirect.set_cookie(
        key=_GOOGLE_STATE_COOKIE,
        value=json.dumps({"state": state, "verifier": code_verifier, "next": safe_next}),
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
        max_age=600,
    )
    return redirect


@router.get(
    "/google/callback",
    summary="Complete Google OAuth 2.0 sign-in and create a session",
)
async def google_oauth_callback(
    request: Request,
    db: DbSessionDep,
    settings: SettingsDep,
    client_ip: ClientIpDep,
    hasher: PasswordHasherDep,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    login_fail_url = f"{settings.app_public_url.rstrip('/')}/login?error=google_failed"

    def _clear_and_redirect(target: str) -> RedirectResponse:
        resp = RedirectResponse(url=target, status_code=status.HTTP_302_FOUND)
        resp.delete_cookie(
            key=_GOOGLE_STATE_COOKIE,
            path="/",
            secure=settings.cookie_secure,
            httponly=True,
            samesite="lax",
        )
        return resp

    if error or not code or not state:
        return _clear_and_redirect(login_fail_url)

    raw_cookie = request.cookies.get(_GOOGLE_STATE_COOKIE)
    if not raw_cookie:
        return _clear_and_redirect(login_fail_url)
    try:
        saved = json.loads(raw_cookie)
        expected_state = saved["state"]
        code_verifier = saved["verifier"]
        next_path = safe_oauth_next_path(saved.get("next"))
    except (ValueError, KeyError, TypeError):
        return _clear_and_redirect(login_fail_url)

    if not isinstance(expected_state, str) or not secrets.compare_digest(
        expected_state, state
    ):
        return _clear_and_redirect(login_fail_url)

    try:
        issued = await login_with_google_code(
            db,
            code=code,
            code_verifier=str(code_verifier),
            settings=settings,
            client_ip=client_ip,
            user_agent=request.headers.get("user-agent"),
            hasher=hasher,
        )
    except Exception:
        return _clear_and_redirect(login_fail_url)

    target = f"{settings.app_public_url.rstrip('/')}{next_path}"
    redirect = _clear_and_redirect(target)
    set_auth_cookies(
        redirect,
        settings=settings,
        session_token=issued.session_token,
        csrf_token=issued.csrf_token,
    )
    return redirect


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
        username=payload.username,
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
        email=str(payload.identifier or payload.email or ""),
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
