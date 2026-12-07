import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse

logger = logging.getLogger(__name__)

DEVELOPER_NAME = "Rishabh Kumar"
DEVELOPER_INSTAGRAM_URL = "https://instagram.com/rishabhsahill"


def _is_unconfigured_smtp() -> bool:
    """Return True if SMTP backend is active without SMTP credentials configured."""
    backend = (getattr(settings, "EMAIL_BACKEND", "") or "").lower()
    if "smtp" in backend:
        host_user = (getattr(settings, "EMAIL_HOST_USER", "") or "").strip()
        host_password = (getattr(settings, "EMAIL_HOST_PASSWORD", "") or "").strip()
        return not (host_user and host_password)
    return False


def _from_email() -> str:
    configured = (getattr(settings, "DEFAULT_FROM_EMAIL", "") or "").strip()
    if configured:
        return configured
    host_user = (getattr(settings, "EMAIL_HOST_USER", "") or "").strip()
    return host_user or "noreply@careerforge.local"


def send_branded_email(
    *,
    subject: str,
    to_email: str,
    heading: str,
    intro: str,
    highlights: list[str] | None = None,
    cta_label: str | None = None,
    cta_url: str | None = None,
) -> bool:
    """Send an HTML + plain-text CareerForge email with developer attribution footer."""
    recipient = (to_email or "").strip()
    if not recipient or _is_unconfigured_smtp():
        return False

    context = {
        "heading": heading,
        "intro": intro,
        "highlights": highlights or [],
        "cta_label": cta_label or "",
        "cta_url": cta_url or "",
        "developer_name": DEVELOPER_NAME,
        "developer_instagram_url": DEVELOPER_INSTAGRAM_URL,
    }
    text_body = render_to_string("emails/careerforge_notification.txt", context)
    html_body = render_to_string("emails/careerforge_notification.html", context)

    try:
        msg = EmailMultiAlternatives(
            subject=subject,
            body=text_body,
            from_email=_from_email(),
            to=[recipient],
        )
        msg.attach_alternative(html_body, "text/html")
        msg.send(fail_silently=False)
        return True
    except Exception as exc:
        logger.warning("Failed to send CareerForge email to %s: %s", recipient, exc)
        return False


def send_profile_created_email(user, created_via: str = "profile", request=None) -> bool:
    """Send a welcome/confirmation email when a user creates an account or completes their profile."""
    email = (getattr(user, "email", "") or "").strip()
    if not email:
        return False

    display_name = user.get_full_name().strip() or user.first_name.strip() or user.username
    profile_url = (
        request.build_absolute_uri(reverse("profile_detail"))
        if request is not None
        else "/profile/"
    )

    if created_via == "signup":
        subject = "Welcome to CareerForge AI — Your Profile Is Created"
        heading = f"Welcome to CareerForge AI, {display_name}!"
        intro = (
            "Your CareerForge AI account and career profile have been created. "
            "You can build ATS-friendly resumes, scan PDFs with OCR, optimize LinkedIn copy, and match job descriptions."
        )
        highlights = [
            "Complete your education, skills, and projects—or import directly from BCETHub.",
            "Generate multipage PDF and DOCX resumes using verified facts only.",
        ]
    elif created_via == "bcethub":
        subject = "BCETHub Portfolio Synced — CareerForge AI"
        heading = f"Your CareerForge Profile Is Synced, {display_name}"
        intro = (
            "Your BCETHub portfolio details have been imported into your CareerForge AI career profile."
        )
        highlights = [
            "Review your imported headline, skills, education, and projects on My Profile.",
            "Generate a tailored resume or match against a job description in one click.",
        ]
    else:
        subject = "Your CareerForge AI Profile Is Ready"
        heading = f"Career Profile Created, {display_name}"
        intro = (
            "Your CareerForge AI profile details have been saved successfully and are ready for resume building and AI analysis."
        )
        highlights = [
            "Your verified profile info feeds directly into all 6 resume templates.",
            "Run an ATS check or job description match anytime from your workspace.",
        ]

    return send_branded_email(
        subject=subject,
        to_email=email,
        heading=heading,
        intro=intro,
        highlights=highlights,
        cta_label="Open My Profile",
        cta_url=profile_url,
    )
