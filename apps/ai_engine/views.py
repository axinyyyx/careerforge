from django.contrib import messages
from django.shortcuts import redirect, render

from apps.accounts.guest import workspace_access_required

from apps.ai_engine.catalog import get_default_model, get_provider_status_summary
from apps.ai_engine.forms import AISettingsForm
from apps.ai_engine.services.manager import get_or_create_ai_settings


@workspace_access_required
def ai_settings_view(request):
    """Manage user AI provider/model preferences and display safe server key readiness."""
    ai_settings = get_or_create_ai_settings(request.user)
    if request.method == "POST":
        form = AISettingsForm(request.POST, ai_settings=ai_settings)
        if form.is_valid():
            ai_settings.default_provider = form.cleaned_data["default_provider"]
            ai_settings.default_model = form.cleaned_data["default_model"]

            per_feature = {}
            for key, field_name in [
                ("resume_analysis", "resume_analysis_provider"),
                ("linkedin", "linkedin_provider"),
                ("job_match", "job_match_provider"),
            ]:
                p = form.cleaned_data.get(field_name)
                if p:
                    per_feature[key] = {"provider": p, "model": get_default_model(p)}
            ai_settings.per_feature_preferences = per_feature
            ai_settings.save()
            messages.success(request, "AI provider preferences saved.")
            return redirect("ai_settings")
    else:
        form = AISettingsForm(ai_settings=ai_settings)

    return render(
        request,
        "ai_engine/ai_settings.html",
        {
            "form": form,
            "ai_settings": ai_settings,
            "provider_status": get_provider_status_summary(),
        },
    )
