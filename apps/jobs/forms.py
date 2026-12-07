from django import forms
from django.core.exceptions import ValidationError

from apps.ai_engine.forms import all_model_choices, normalize_provider_model_pair, provider_models_json
from apps.ai_engine.models import AISettings
from apps.resumes.models import Resume


class JobMatchForm(forms.Form):
    """Compare a user's saved resume or Career Profile against a pasted JD."""

    resume = forms.ModelChoiceField(
        queryset=Resume.objects.none(),
        required=False,
        empty_label="Use my saved Career Profile",
        label="Compare using",
    )
    job_title = forms.CharField(
        max_length=180,
        label="Target job title",
        widget=forms.TextInput(attrs={"placeholder": "e.g., Junior Python / Django Developer"}),
    )
    company = forms.CharField(
        max_length=160,
        required=False,
        label="Company (optional)",
    )
    job_description = forms.CharField(
        label="Paste job description",
        widget=forms.Textarea(attrs={"rows": 7, "placeholder": "Paste the full job description requirements here."}),
    )
    provider = forms.ChoiceField(
        choices=AISettings.PROVIDER_CHOICES,
        label="AI Provider",
        widget=forms.Select(attrs={"data-provider-select": "true"}),
    )
    model = forms.ChoiceField(
        choices=all_model_choices,
        required=False,
        label="Model",
        widget=forms.Select(attrs={"data-model-select": "true", "data-models-map": provider_models_json()}),
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            self.fields["resume"].queryset = Resume.objects.filter(user=user).order_by("-updated_at")

    def clean_job_description(self):
        jd = self.cleaned_data["job_description"].strip()
        if len(jd) < 30:
            raise ValidationError("Please paste a fuller job description (at least 30 characters).")
        return jd

    def clean(self):
        cleaned = super().clean()
        provider = cleaned.get("provider")
        if provider:
            cleaned["model"] = normalize_provider_model_pair(provider, cleaned.get("model"))
        return cleaned
