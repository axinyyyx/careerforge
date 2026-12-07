"""
Guest session management for login-free workspace usage.
Associates an isolated guest User with a signed persistent cookie (cf_guest_token)
so all workspace features work immediately without signup, while preserving strict
per-user/per-guest ownership isolation.
"""

import uuid
from functools import wraps
from django.contrib.auth import get_user_model, login
from django.core.signing import BadSignature, Signer
from django.db import transaction

from apps.profiles.models import (
    Certification,
    Education,
    Experience,
    Project,
    Skill,
    UserProfile,
)

GUEST_COOKIE_NAME = "cf_guest_token"
GUEST_USERNAME_PREFIX = "guest_"
GUEST_COOKIE_MAX_AGE = 60 * 60 * 24 * 30  # 30 days

User = get_user_model()


def is_guest_user(user) -> bool:
    """Return True if the user object is an auto-provisioned guest workspace user."""
    if not user or not getattr(user, "is_authenticated", False):
        return False
    return str(getattr(user, "username", "")).startswith(GUEST_USERNAME_PREFIX) and not user.has_usable_password()


def _sign_token(token: str) -> str:
    return Signer(salt="careerforge.guest").sign(token)


def _unsign_token(signed_value: str) -> str | None:
    if not signed_value:
        return None
    try:
        token = Signer(salt="careerforge.guest").unsign(signed_value)
        if token and token.isalnum() and len(token) <= 32:
            return token
    except BadSignature:
        return None
    return None


def get_or_create_guest_user(request):
    """
    Return the current authenticated user, or restore/create an isolated guest User
    linked via a signed persistent cookie and Django session.
    """
    if request.user.is_authenticated:
        return request.user

    token = _unsign_token(request.COOKIES.get(GUEST_COOKIE_NAME, ""))
    guest_user = None
    if token:
        guest_user = User.objects.filter(username=f"{GUEST_USERNAME_PREFIX}{token}").first()
        if guest_user and guest_user.has_usable_password():
            # Never hijack a registered account
            guest_user = None

    if guest_user is None:
        token = uuid.uuid4().hex[:16]
        guest_user = User(
            username=f"{GUEST_USERNAME_PREFIX}{token}",
            first_name="Guest",
            last_name="User",
            email="",
        )
        guest_user.set_unusable_password()
        guest_user.save()
        UserProfile.objects.get_or_create(
            user=guest_user,
            defaults={"onboarding_status": UserProfile.ONBOARDING_SKIPPED},
        )

    login(request, guest_user, backend="django.contrib.auth.backends.ModelBackend")
    request._cf_set_guest_token = token
    return guest_user


def workspace_access_required(view_func):
    """
    Allow both registered users and login-free guest sessions to access workspace views.
    Automatically provisions an isolated guest session + cookie for anonymous visitors.
    """
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            get_or_create_guest_user(request)
        return view_func(request, *args, **kwargs)

    return _wrapped


class GuestCookieMiddleware:
    """Attach the signed persistent guest cookie whenever a guest session is started/restored."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        token = getattr(request, "_cf_set_guest_token", None)
        if token:
            response.set_cookie(
                GUEST_COOKIE_NAME,
                _sign_token(token),
                max_age=GUEST_COOKIE_MAX_AGE,
                httponly=True,
                samesite="Lax",
            )
        if getattr(request, "_cf_clear_guest_cookie", False):
            response.delete_cookie(GUEST_COOKIE_NAME)
        return response


@transaction.atomic
def migrate_guest_data_to_user(guest_user, target_user) -> None:
    """Move all career records from a temporary guest user to a newly signed-up user."""
    if not is_guest_user(guest_user) or guest_user.pk == target_user.pk:
        return

    guest_profile = UserProfile.objects.filter(user=guest_user).first()
    target_profile, _ = UserProfile.objects.get_or_create(user=target_user)
    if guest_profile:
        for field in ("photo", "phone", "location", "headline", "summary", "website", "github_url", "linkedin_url", "portfolio_url"):
            guest_val = getattr(guest_profile, field)
            if guest_val and not getattr(target_profile, field):
                setattr(target_profile, field, guest_val)
        if guest_profile.onboarding_status != UserProfile.ONBOARDING_PENDING:
            target_profile.onboarding_status = guest_profile.onboarding_status
        target_profile.save()
        guest_profile.delete()

    for model_cls in (Education, Experience, Project, Skill, Certification):
        model_cls.objects.filter(user=guest_user).update(user=target_user)

    for rel_name in ("resumes", "resume_analyses", "resume_suggestions", "linkedin_profiles", "linkedin_analyses", "job_matches"):
        if hasattr(guest_user, rel_name):
            getattr(guest_user, rel_name).all().update(user=target_user)

    if hasattr(guest_user, "ai_settings"):
        try:
            guest_user.ai_settings.delete()
        except Exception:
            pass

    guest_user.delete()
