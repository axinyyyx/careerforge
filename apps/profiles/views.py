import mimetypes
from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render

from apps.accounts.emails import send_profile_created_email
from apps.accounts.guest import workspace_access_required

from .forms import (
    BCETHubImportForm,
    CertificationForm,
    EducationForm,
    ExperienceForm,
    ProjectForm,
    SkillForm,
    UserProfileForm,
)
from .models import Certification, Education, Experience, Project, Skill, UserProfile
from .services import compute_profile_completion, get_or_create_user_profile
from .services_bcethub import (
    BCETHubError,
    fetch_bcethub_profile,
    import_bcethub_profile_for_user,
)


@workspace_access_required
def profile_detail_view(request):
    """Display the authenticated user's full career profile and sections."""
    profile = get_or_create_user_profile(request.user)
    completion = compute_profile_completion(request.user)
    return render(
        request,
        "profiles/profile_detail.html",
        {
            "profile": profile,
            "completion": completion,
            "educations": request.user.educations.all(),
            "experiences": request.user.experiences.all(),
            "projects": request.user.projects.all(),
            "skills": request.user.skills.all(),
            "certifications": request.user.certifications.all(),
            "skill_form": SkillForm(),
        },
    )


@workspace_access_required
def profile_edit_view(request):
    """Edit personal details, contact info, headline, summary, and optional photo."""
    profile = get_or_create_user_profile(request.user)
    if request.method == "POST":
        prev_email = (request.user.email or "").strip()
        had_basics = bool(
            profile.headline.strip()
            or profile.summary.strip()
            or profile.phone.strip()
            or profile.location.strip()
        )
        form = UserProfileForm(request.POST, request.FILES, instance=profile, user=request.user)
        if form.is_valid():
            old_photo_name = profile.photo.name if profile.photo else None
            saved_profile = form.save()
            if "photo" in request.FILES and old_photo_name and old_photo_name != saved_profile.photo.name:
                saved_profile.photo.storage.delete(old_photo_name)
            if saved_profile.onboarding_status == UserProfile.ONBOARDING_PENDING:
                saved_profile.onboarding_status = UserProfile.ONBOARDING_SCRATCH
                saved_profile.save(update_fields=["onboarding_status", "updated_at"])
            new_email = (request.user.email or "").strip()
            if new_email and (not prev_email or new_email != prev_email or not had_basics):
                send_profile_created_email(request.user, created_via="profile", request=request)
            messages.success(request, "Personal profile saved.")
            return redirect("profile_detail")
    else:
        form = UserProfileForm(instance=profile, user=request.user)

    return render(request, "profiles/profile_edit.html", {"form": form, "profile": profile})


@workspace_access_required
def profile_photo_view(request):
    """Serve the authenticated owner's profile photo securely."""
    profile = get_object_or_404(UserProfile, user=request.user)
    if not profile.photo:
        raise Http404("No profile photo found.")
    try:
        file_handle = profile.photo.open("rb")
    except OSError as exc:
        raise Http404("Profile photo unavailable.") from exc
    content_type, _ = mimetypes.guess_type(profile.photo.name)
    return FileResponse(file_handle, content_type=content_type or "application/octet-stream")


def _crud_item_add_edit(request, model_cls, form_cls, section_title: str, pk=None):
    """Shared ownership-checked helper for adding/editing profile career items."""
    instance = get_object_or_404(model_cls, pk=pk, user=request.user) if pk is not None else None
    if request.method == "POST":
        form = form_cls(request.POST, instance=instance)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.user = request.user
            obj.save()
            messages.success(request, f"{section_title} saved.")
            return redirect("profile_detail")
    else:
        form = form_cls(instance=instance)

    return render(
        request,
        "profiles/section_form.html",
        {
            "form": form,
            "section_title": section_title,
            "is_edit": instance is not None,
        },
    )


def _crud_item_delete(request, model_cls, section_title: str, pk: int):
    """Shared ownership-checked helper for deleting profile career items."""
    obj = get_object_or_404(model_cls, pk=pk, user=request.user)
    if request.method == "POST":
        obj.delete()
        messages.success(request, f"{section_title} deleted.")
        return redirect("profile_detail")
    return render(
        request,
        "profiles/section_confirm_delete.html",
        {"object": obj, "section_title": section_title},
    )


@workspace_access_required
def education_add_view(request):
    return _crud_item_add_edit(request, Education, EducationForm, "Education")


@workspace_access_required
def education_edit_view(request, pk):
    return _crud_item_add_edit(request, Education, EducationForm, "Education", pk=pk)


@workspace_access_required
def education_delete_view(request, pk):
    return _crud_item_delete(request, Education, "Education", pk=pk)


@workspace_access_required
def experience_add_view(request):
    return _crud_item_add_edit(request, Experience, ExperienceForm, "Experience")


@workspace_access_required
def experience_edit_view(request, pk):
    return _crud_item_add_edit(request, Experience, ExperienceForm, "Experience", pk=pk)


@workspace_access_required
def experience_delete_view(request, pk):
    return _crud_item_delete(request, Experience, "Experience", pk=pk)


@workspace_access_required
def project_add_view(request):
    return _crud_item_add_edit(request, Project, ProjectForm, "Project")


@workspace_access_required
def project_edit_view(request, pk):
    return _crud_item_add_edit(request, Project, ProjectForm, "Project", pk=pk)


@workspace_access_required
def project_delete_view(request, pk):
    return _crud_item_delete(request, Project, "Project", pk=pk)


@workspace_access_required
def skill_add_view(request):
    """Add a skill with HTMX partial support and full-page fallback."""
    if request.method == "POST":
        form = SkillForm(request.POST)
        if form.is_valid():
            skill = form.save(commit=False)
            skill.user = request.user
            skill.save()
            if getattr(request, "htmx", False):
                return render(
                    request,
                    "profiles/partials/skills_list.html",
                    {"skills": request.user.skills.all(), "skill_form": SkillForm()},
                )
            messages.success(request, "Skill added.")
            return redirect("profile_detail")
        if getattr(request, "htmx", False):
            return render(
                request,
                "profiles/partials/skills_list.html",
                {"skills": request.user.skills.all(), "skill_form": form},
            )
    else:
        form = SkillForm()

    return render(
        request,
        "profiles/section_form.html",
        {"form": form, "section_title": "Skill", "is_edit": False},
    )


@workspace_access_required
def skill_delete_view(request, pk):
    """Delete an owned skill with HTMX partial support and full-page fallback."""
    skill = get_object_or_404(Skill, pk=pk, user=request.user)
    if request.method == "POST":
        skill.delete()
        if getattr(request, "htmx", False):
            return render(
                request,
                "profiles/partials/skills_list.html",
                {"skills": request.user.skills.all(), "skill_form": SkillForm()},
            )
        messages.success(request, "Skill deleted.")
        return redirect("profile_detail")
    return render(
        request,
        "profiles/section_confirm_delete.html",
        {"object": skill, "section_title": "Skill"},
    )


@workspace_access_required
def certification_add_view(request):
    return _crud_item_add_edit(request, Certification, CertificationForm, "Certification")


@workspace_access_required
def certification_edit_view(request, pk):
    return _crud_item_add_edit(request, Certification, CertificationForm, "Certification", pk=pk)


@workspace_access_required
def certification_delete_view(request, pk):
    return _crud_item_delete(request, Certification, "Certification", pk=pk)


@workspace_access_required
def bcethub_import_view(request):
    """Import portfolio profile, education, projects, and skills from BCETHub."""
    profile = get_or_create_user_profile(request.user)
    if request.method == "POST":
        form = BCETHubImportForm(request.POST)
        if form.is_valid():
            username = form.cleaned_data["identifier"]
            try:
                payload = fetch_bcethub_profile(username)
                summary = import_bcethub_profile_for_user(request.user, payload)
            except BCETHubError as exc:
                form.add_error("identifier", str(exc))
            else:
                send_profile_created_email(request.user, created_via="bcethub", request=request)
                messages.success(
                    request,
                    (
                        f"Imported BCETHub portfolio for @{summary['username'] or username}: "
                        f"+{summary['educations_added']} education, "
                        f"+{summary['projects_added']} projects, "
                        f"+{summary['skills_added']} skills, "
                        f"+{summary['certifications_added']} certifications."
                    ),
                )
                return redirect("profile_detail")
    else:
        form = BCETHubImportForm()

    return render(
        request,
        "profiles/bcethub_import.html",
        {"form": form, "profile": profile},
    )
