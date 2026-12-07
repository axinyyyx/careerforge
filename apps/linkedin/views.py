from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from apps.accounts.guest import workspace_access_required

from apps.ai_engine.services.manager import get_or_create_ai_settings
from apps.linkedin.forms import (
    LinkedInAnalyzeForm,
    LinkedInImportPDFForm,
    LinkedInPostDraftForm,
    LinkedInProfileForm,
)
from apps.linkedin.models import LinkedInAnalysis, LinkedInProfile
from apps.linkedin.services import (
    LinkedInImportError,
    generate_post_draft,
    parse_linkedin_pdf,
    prefill_linkedin_from_career_profile,
    run_linkedin_analysis,
)


def _get_or_create_active_linkedin_profile(user) -> LinkedInProfile:
    li_profile = LinkedInProfile.objects.filter(user=user).first()
    if li_profile is None:
        seed = prefill_linkedin_from_career_profile(user)
        li_profile = LinkedInProfile.objects.create(
            user=user,
            headline=seed["headline"],
            about=seed["about"],
            experience=seed["experience"],
            education=seed["education"],
            projects=seed["projects"],
            skills=seed["skills"],
            source_type=LinkedInProfile.SOURCE_PROFILE,
        )
    return li_profile


@workspace_access_required
def linkedin_profile_view(request):
    """View and edit LinkedIn content manually, plus optional Content Studio post drafting."""
    li_profile = _get_or_create_active_linkedin_profile(request.user)
    ai_prefs = get_or_create_ai_settings(request.user)
    post_result = None

    if request.method == "POST":
        action = request.POST.get("action", "save_profile")
        if action == "draft_post":
            post_form = LinkedInPostDraftForm(request.POST)
            if post_form.is_valid():
                post_result = generate_post_draft(
                    user=request.user,
                    facts_text=post_form.cleaned_data["facts"],
                    topic=post_form.cleaned_data.get("topic") or "",
                    provider=post_form.cleaned_data["provider"],
                )
                if post_result["status"] == "error":
                    messages.error(request, post_result["error_message"])
            form = LinkedInProfileForm(
                initial={
                    "target_role": li_profile.target_role,
                    "headline": li_profile.headline,
                    "about": li_profile.about,
                    "experience_lines": "\n".join(li_profile.experience or []),
                    "projects_lines": "\n".join(li_profile.projects or []),
                    "education_lines": "\n".join(li_profile.education or []),
                    "skills_csv": ", ".join(li_profile.skills or []),
                }
            )
        else:
            form = LinkedInProfileForm(request.POST)
            post_form = LinkedInPostDraftForm(initial={"provider": ai_prefs.default_provider})
            if form.is_valid():
                li_profile.target_role = form.cleaned_data["target_role"].strip()
                li_profile.headline = form.cleaned_data["headline"].strip()
                li_profile.about = form.cleaned_data["about"].strip()
                li_profile.experience = [s.strip() for s in form.cleaned_data["experience_lines"].splitlines() if s.strip()]
                li_profile.projects = [s.strip() for s in form.cleaned_data["projects_lines"].splitlines() if s.strip()]
                li_profile.education = [s.strip() for s in form.cleaned_data["education_lines"].splitlines() if s.strip()]
                li_profile.skills = [s.strip() for s in form.cleaned_data["skills_csv"].split(",") if s.strip()]
                li_profile.source_type = LinkedInProfile.SOURCE_MANUAL
                li_profile.save()
                messages.success(request, "LinkedIn profile content saved.")
                return redirect("linkedin_profile")
    else:
        form = LinkedInProfileForm(
            initial={
                "target_role": li_profile.target_role,
                "headline": li_profile.headline,
                "about": li_profile.about,
                "experience_lines": "\n".join(li_profile.experience or []),
                "projects_lines": "\n".join(li_profile.projects or []),
                "education_lines": "\n".join(li_profile.education or []),
                "skills_csv": ", ".join(li_profile.skills or []),
            }
        )
        post_form = LinkedInPostDraftForm(initial={"provider": ai_prefs.default_provider})

    analyze_form = LinkedInAnalyzeForm(initial={"provider": ai_prefs.default_provider, "model": ai_prefs.default_model})
    analyses = li_profile.analyses.order_by("-created_at")[:10]

    return render(
        request,
        "linkedin/linkedin_profile.html",
        {
            "li_profile": li_profile,
            "form": form,
            "analyze_form": analyze_form,
            "post_form": post_form,
            "post_result": post_result,
            "analyses": analyses,
        },
    )


@workspace_access_required
def linkedin_import_view(request):
    """Import an exported LinkedIn PDF manually."""
    li_profile = _get_or_create_active_linkedin_profile(request.user)
    if request.method == "POST":
        form = LinkedInImportPDFForm(request.POST, request.FILES)
        if form.is_valid():
            try:
                text = parse_linkedin_pdf(form.cleaned_data["pdf_file"])
            except LinkedInImportError as exc:
                form.add_error("pdf_file", str(exc))
            else:
                li_profile.raw_imported_text = text
                if form.cleaned_data.get("target_role"):
                    li_profile.target_role = form.cleaned_data["target_role"].strip()
                li_profile.source_type = LinkedInProfile.SOURCE_PDF
                li_profile.save()
                messages.success(request, "Exported LinkedIn PDF text imported. You can now run AI optimization.")
                return redirect("linkedin_profile")
    else:
        form = LinkedInImportPDFForm(initial={"target_role": li_profile.target_role})

    return render(request, "linkedin/linkedin_import.html", {"form": form, "li_profile": li_profile})


@workspace_access_required
def linkedin_analyze_view(request, pk: int):
    """Run AI optimization on an owned LinkedInProfile."""
    li_profile = get_object_or_404(LinkedInProfile, pk=pk, user=request.user)
    if request.method == "POST":
        form = LinkedInAnalyzeForm(request.POST)
        if form.is_valid():
            analysis = run_linkedin_analysis(
                user=request.user,
                li_profile=li_profile,
                provider=form.cleaned_data["provider"],
                model=(form.cleaned_data.get("model") or "").strip() or None,
            )
            if analysis.status == LinkedInAnalysis.STATUS_COMPLETED:
                messages.success(request, "LinkedIn optimization suggestions ready.")
            else:
                messages.error(request, analysis.error_message or "LinkedIn analysis failed.")
            return redirect("linkedin_analysis_detail", pk=analysis.pk)
    return redirect("linkedin_profile")


@workspace_access_required
def linkedin_analysis_detail_view(request, pk: int):
    """Display copy-ready LinkedIn headline, About, experience, project, and skill suggestions."""
    analysis = get_object_or_404(
        LinkedInAnalysis.objects.select_related("profile"),
        pk=pk,
        user=request.user,
    )
    return render(
        request,
        "linkedin/linkedin_analysis_detail.html",
        {
            "analysis": analysis,
            "li_profile": analysis.profile,
            "suggestions": analysis.suggestions or {},
            "findings": analysis.findings or {},
        },
    )
