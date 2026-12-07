from django import forms
from apps.ai_engine.forms import all_model_choices, normalize_provider_model_pair, provider_models_json
from apps.ai_engine.models import AISettings


class LinkedInProfileForm(forms.Form):
    """Manual LinkedIn profile editor form."""

    target_role = forms.CharField(
        max_length=160,
        required=False,
        label="Target role",
        widget=forms.TextInput(attrs={"placeholder": "e.g., Junior Backend Developer"}),
    )
    headline = forms.CharField(
        max_length=240,
        required=False,
        label="Current LinkedIn headline",
    )
    about = forms.CharField(
        required=False,
        label="About section",
        widget=forms.Textarea(attrs={"rows": 4}),
    )
    experience_lines = forms.CharField(
        required=False,
        label="Experience entries (one per line)",
        widget=forms.Textarea(attrs={"rows": 4}),
    )
    projects_lines = forms.CharField(
        required=False,
        label="Projects (one per line)",
        widget=forms.Textarea(attrs={"rows": 3}),
    )
    education_lines = forms.CharField(
        required=False,
        label="Education (one per line)",
        widget=forms.Textarea(attrs={"rows": 2}),
    )
    skills_csv = forms.CharField(
        required=False,
        label="Skills (comma-separated)",
        widget=forms.TextInput(attrs={"placeholder": "Python, Django, SQL, Git"}),
    )


class LinkedInImportPDFForm(forms.Form):
    """Import an exported LinkedIn PDF manually (no login/scraping)."""

    target_role = forms.CharField(max_length=160, required=False, label="Target role")
    pdf_file = forms.FileField(
        label="Exported LinkedIn PDF",
        widget=forms.ClearableFileInput(attrs={"accept": ".pdf,application/pdf"}),
    )


class LinkedInAnalyzeForm(forms.Form):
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

    def clean(self):
        cleaned = super().clean()
        provider = cleaned.get("provider")
        if provider:
            cleaned["model"] = normalize_provider_model_pair(provider, cleaned.get("model"))
        return cleaned


class LinkedInPostDraftForm(forms.Form):
    topic = forms.CharField(max_length=140, required=False, label="Post topic")
    facts = forms.CharField(
        label="Factual notes (only facts you want shared)",
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Describe what you actually built, learned, or shipped."}),
    )
    provider = forms.ChoiceField(choices=AISettings.PROVIDER_CHOICES, label="AI Provider")
