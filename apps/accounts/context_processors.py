from django.conf import settings
from apps.accounts.guest import is_guest_user


def workspace_context(request):
    """Expose guest session status, current theme cookie, and optional GSC verification token."""
    theme = request.COOKIES.get("cf_theme", "light")
    if theme not in ("light", "dark"):
        theme = "light"
    return {
        "is_guest_mode": is_guest_user(getattr(request, "user", None)),
        "cf_theme": theme,
        "google_site_verification": getattr(settings, "GOOGLE_SITE_VERIFICATION", ""),
    }
