from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.html import escape
from django.views.decorators.http import require_POST

from apps.accounts.guest import (
    get_or_create_guest_user,
    is_guest_user,
    migrate_guest_data_to_user,
    workspace_access_required,
)
from apps.profiles.models import UserProfile
from apps.profiles.services import compute_profile_completion, get_or_create_user_profile
from .emails import send_profile_created_email
from .forms import AccountDeleteConfirmForm, AccountUpdateForm, SignUpForm


def home_view(request):
    """Public landing page explaining CareerForge AI capabilities."""
    return render(
        request,
        "home.html",
        {"is_guest": is_guest_user(request.user)},
    )


def privacy_policy_view(request):
    """Public privacy policy page."""
    return render(request, "accounts/privacy_policy.html")


def terms_of_service_view(request):
    """Public terms of service page."""
    return render(request, "accounts/terms_of_service.html")


def robots_txt_view(request):
    """Serve robots.txt for Google Search Console and search engine crawlers."""
    sitemap_url = request.build_absolute_uri(reverse("sitemap_xml"))
    lines = [
        "User-agent: *",
        "Allow: /",
        "Allow: /privacy/",
        "Allow: /terms/",
        "Disallow: /admin/",
        "Disallow: /dashboard/",
        "Disallow: /profile/",
        "Disallow: /resumes/",
        "Disallow: /linkedin/",
        "Disallow: /jobs/",
        "Disallow: /settings/",
        "Disallow: /onboarding/",
        "Disallow: /guest/",
        f"Sitemap: {sitemap_url}",
    ]
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain; charset=utf-8")


def sitemap_xml_view(request):
    """Serve dynamic XML sitemap of public pages for Google Search Console."""
    public_routes = [
        ("home", "weekly", "1.0"),
        ("privacy_policy", "monthly", "0.5"),
        ("terms_of_service", "monthly", "0.5"),
    ]
    url_entries = []
    for route_name, changefreq, priority in public_routes:
        loc = escape(request.build_absolute_uri(reverse(route_name)))
        url_entries.append(
            f"  <url>\n"
            f"    <loc>{loc}</loc>\n"
            f"    <changefreq>{changefreq}</changefreq>\n"
            f"    <priority>{priority}</priority>\n"
            f"  </url>"
        )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(url_entries)
        + "\n</urlset>\n"
    )
    return HttpResponse(xml, content_type="application/xml; charset=utf-8")


def guest_start_view(request):
    """Start or resume a login-free guest workspace immediately."""
    if not request.user.is_authenticated:
        get_or_create_guest_user(request)
        messages.info(
            request,
            "Guest workspace active! Your work is saved via browser cookies, localStorage, and your private guest session.",
        )
    return redirect("dashboard")


@require_POST
def guest_clear_view(request):
    """Clear guest session and delete temporary guest data."""
    if is_guest_user(request.user):
        guest = request.user
        profile = getattr(guest, "profile", None)
        if profile and profile.photo:
            profile.photo.delete(save=False)
        if hasattr(guest, "resumes"):
            for res in guest.resumes.all():
                if res.source_file:
                    res.source_file.delete(save=False)
        logout(request)
        guest.delete()
        request._cf_clear_guest_cookie = True
        messages.success(request, "Guest workspace cleared.")
    return redirect("home")


def signup_view(request):
    """Register a new user using Django session authentication; migrates guest data if present."""
    if request.user.is_authenticated and not is_guest_user(request.user):
        return redirect("dashboard")

    if request.method == "POST":
        form = SignUpForm(request.POST)
        if form.is_valid():
            previous_guest = request.user if is_guest_user(request.user) else None
            user = form.save()
            get_or_create_user_profile(user)
            if previous_guest is not None:
                migrate_guest_data_to_user(previous_guest, user)
                request._cf_clear_guest_cookie = True
                messages.success(request, "Account created and your guest workspace data was saved to it!")
            else:
                messages.success(request, "Welcome to CareerForge AI! Choose how you would like to start.")
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            send_profile_created_email(user, created_via="signup", request=request)
            return redirect("dashboard" if previous_guest is not None else "onboarding")
    else:
        form = SignUpForm()

    return render(request, "accounts/signup.html", {"form": form, "is_guest": is_guest_user(request.user)})


class CareerForgeLoginView(LoginView):
    """Session login view redirecting first-time users to onboarding."""

    template_name = "accounts/login.html"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not is_guest_user(request.user):
            return redirect("dashboard")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        self.request._cf_clear_guest_cookie = True
        return response

    def get_success_url(self):
        next_url = self.get_redirect_url()
        if next_url:
            return next_url
        profile = get_or_create_user_profile(self.request.user)
        if profile.onboarding_status == UserProfile.ONBOARDING_PENDING:
            return reverse("onboarding")
        return reverse("dashboard")


@workspace_access_required
def onboarding_view(request):
    """First-login onboarding choice: upload existing resume vs build from scratch."""
    profile = get_or_create_user_profile(request.user)

    if request.method == "POST":
        choice = request.POST.get("choice", "").strip()
        if choice == UserProfile.ONBOARDING_EXISTING:
            profile.onboarding_status = UserProfile.ONBOARDING_EXISTING
            profile.save(update_fields=["onboarding_status", "updated_at"])
            messages.info(request, "Upload your existing PDF or DOCX resume to begin analysis.")
            return redirect("resume_upload")
        elif choice == UserProfile.ONBOARDING_SCRATCH:
            profile.onboarding_status = UserProfile.ONBOARDING_SCRATCH
            profile.save(update_fields=["onboarding_status", "updated_at"])
            messages.success(request, "Let's build your career profile step by step.")
            return redirect("profile_edit")
        elif choice == UserProfile.ONBOARDING_SKIPPED:
            profile.onboarding_status = UserProfile.ONBOARDING_SKIPPED
            profile.save(update_fields=["onboarding_status", "updated_at"])
            messages.info(request, "Onboarding skipped. You can complete your profile any time.")
            return redirect("dashboard")
        else:
            messages.error(request, "Please choose one of the starting options.")

    return render(request, "accounts/onboarding.html", {"profile": profile})


@workspace_access_required
def dashboard_view(request):
    """User or guest workspace dashboard showing completion, resumes, and recent activity."""
    profile = get_or_create_user_profile(request.user)
    completion = compute_profile_completion(request.user)

    resumes = list(request.user.resumes.order_by("-updated_at")[:5]) if hasattr(request.user, "resumes") else []
    analyses = (
        list(request.user.resume_analyses.select_related("resume").order_by("-created_at")[:5])
        if hasattr(request.user, "resume_analyses")
        else []
    )
    job_matches = (
        list(request.user.job_matches.select_related("resume").order_by("-created_at")[:5])
        if hasattr(request.user, "job_matches")
        else []
    )

    return render(
        request,
        "dashboard/index.html",
        {
            "profile": profile,
            "completion": completion,
            "resumes": resumes,
            "analyses": analyses,
            "job_matches": job_matches,
            "is_guest": is_guest_user(request.user),
        },
    )


@workspace_access_required
def account_settings_view(request):
    """Manage user identity or upgrade a guest session to a permanent account."""
    guest_mode = is_guest_user(request.user)
    if guest_mode:
        return render(
            request,
            "accounts/account_settings.html",
            {"form": None, "is_guest": True},
        )

    if request.method == "POST":
        form = AccountUpdateForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Account details updated.")
            return redirect("account_settings")
    else:
        form = AccountUpdateForm(instance=request.user)

    return render(
        request,
        "accounts/account_settings.html",
        {"form": form, "is_guest": False},
    )


@login_required
def account_delete_view(request):
    """User-initiated account and personal data deletion flow."""
    if is_guest_user(request.user):
        return redirect("account_settings")

    if request.method == "POST":
        form = AccountDeleteConfirmForm(request.POST, user=request.user)
        if form.is_valid():
            user = request.user
            profile = getattr(user, "profile", None)
            if profile and profile.photo:
                profile.photo.delete(save=False)
            if hasattr(user, "resumes"):
                for res in user.resumes.all():
                    if res.source_file:
                        res.source_file.delete(save=False)
            logout(request)
            user.delete()
            messages.success(request, "Your account and all saved career data have been permanently deleted.")
            return redirect("home")
    else:
        form = AccountDeleteConfirmForm(user=request.user)

    return render(request, "accounts/account_delete.html", {"form": form})
