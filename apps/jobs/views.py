from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render

from apps.accounts.guest import workspace_access_required

from apps.ai_engine.catalog import get_provider_status_summary
from apps.ai_engine.services.manager import get_or_create_ai_settings
from apps.jobs.forms import JobMatchForm
from apps.jobs.models import JobMatch
from apps.jobs.services import run_job_match


@workspace_access_required
def job_match_history_view(request):
    """Paginated history of job matches owned by the authenticated user."""
    qs = JobMatch.objects.filter(user=request.user).select_related("resume").order_by("-created_at", "-id")
    paginator = Paginator(qs, 10)
    page_obj = paginator.get_page(request.GET.get("page"))
    return render(
        request,
        "jobs/job_match_history.html",
        {
            "page_obj": page_obj,
            "matches": page_obj.object_list,
        },
    )


@workspace_access_required
def job_match_create_view(request):
    """Run a new job-description match against an owned resume or Career Profile."""
    ai_prefs = get_or_create_ai_settings(request.user)
    if request.method == "POST":
        form = JobMatchForm(request.POST, user=request.user)
        if form.is_valid():
            match = run_job_match(
                user=request.user,
                job_title=form.cleaned_data["job_title"],
                company=form.cleaned_data.get("company") or "",
                job_description=form.cleaned_data["job_description"],
                resume=form.cleaned_data.get("resume"),
                provider=form.cleaned_data["provider"],
                model=(form.cleaned_data.get("model") or "").strip() or None,
            )
            if getattr(request, "htmx", False):
                return render(request, "jobs/partials/job_match_result.html", {"match": match})
            if match.status == JobMatch.STATUS_COMPLETED:
                messages.success(request, "Job description match completed.")
            else:
                messages.error(request, match.error_message or "Job match failed.")
            return redirect("job_match_detail", pk=match.pk)
        if getattr(request, "htmx", False):
            return render(
                request,
                "jobs/partials/job_match_form.html",
                {"form": form},
            )
    else:
        form = JobMatchForm(
            user=request.user,
            initial={
                "provider": ai_prefs.default_provider,
                "model": ai_prefs.default_model,
            },
        )

    return render(
        request,
        "jobs/job_match_create.html",
        {
            "form": form,
            "provider_status": get_provider_status_summary(),
        },
    )


@workspace_access_required
def job_match_detail_view(request, pk: int):
    """Display explainable job match results owned by the user."""
    match = get_object_or_404(
        JobMatch.objects.select_related("resume"),
        pk=pk,
        user=request.user,
    )
    return render(request, "jobs/job_match_detail.html", {"match": match})
