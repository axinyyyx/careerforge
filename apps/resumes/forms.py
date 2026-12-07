import json
from django import forms
from django.core.exceptions import ValidationError

from apps.ai_engine.catalog import get_supported_models
from apps.ai_engine.forms import all_model_choices, normalize_provider_model_pair, provider_models_json
from apps.ai_engine.models import AISettings
from apps.resumes.models import Resume
from apps.resumes.services.schema import BASICS_KEYS, normalize_resume_content


class ResumeCreateForm(forms.Form):
    """Create a resume either from saved profile facts or as a blank draft."""

    SOURCE_MODE_CHOICES = [
        ("from_profile", "Generate from my saved Career Profile (Recommended)"),
        ("manual", "Start with a blank structured draft"),
    ]

    title = forms.CharField(
        max_length=180,
        initial="My Career Resume",
        label="Resume title",
    )
    source_mode = forms.ChoiceField(
        choices=SOURCE_MODE_CHOICES,
        initial="from_profile",
        widget=forms.RadioSelect(),
        label="Starting source",
    )
    selected_template = forms.ChoiceField(
        choices=Resume.TEMPLATE_CHOICES,
        initial=Resume.TEMPLATE_MODERN_MINIMAL,
        label="Template",
    )


class ResumeEditForm(forms.Form):
    """Structured resume editor form handling basics + validated section JSON."""

    title = forms.CharField(max_length=180, label="Resume title")
    selected_template = forms.ChoiceField(choices=Resume.TEMPLATE_CHOICES, label="Template")
    status = forms.ChoiceField(choices=Resume.STATUS_CHOICES, label="Status")

    # Basics fields
    full_name = forms.CharField(max_length=180, required=False, label="Full name")
    headline = forms.CharField(max_length=180, required=False, label="Headline")
    email = forms.EmailField(required=False, label="Email")
    phone = forms.CharField(max_length=50, required=False, label="Phone")
    location = forms.CharField(max_length=120, required=False, label="Location")
    website = forms.CharField(max_length=255, required=False, label="Website / Portfolio")
    github = forms.CharField(max_length=255, required=False, label="GitHub URL")
    linkedin = forms.CharField(max_length=255, required=False, label="LinkedIn URL")
    summary = forms.CharField(
        required=False,
        label="Professional summary",
        widget=forms.Textarea(attrs={"rows": 4}),
    )

    structured_payload = forms.CharField(
        required=False,
        widget=forms.HiddenInput(),
    )
    change_summary = forms.CharField(
        max_length=255,
        required=False,
        label="Version note (optional)",
        widget=forms.TextInput(attrs={"placeholder": "e.g., Updated project bullets"}),
    )

    def __init__(self, *args, resume: Resume | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        if resume is not None and not self.is_bound:
            normalized = normalize_resume_content(resume.structured_content)
            self.fields["title"].initial = resume.title
            self.fields["selected_template"].initial = resume.selected_template
            self.fields["status"].initial = resume.status
            for k in BASICS_KEYS:
                self.fields[k].initial = normalized["basics"].get(k, "")
            self.fields["structured_payload"].initial = json.dumps(normalized)

    def clean_structured_payload(self):
        raw_text = (self.cleaned_data.get("structured_payload") or "").strip()
        if not raw_text:
            return normalize_resume_content({})
        try:
            parsed = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise ValidationError("Submitted resume sections were not valid JSON.") from exc
        if not isinstance(parsed, dict):
            raise ValidationError("Resume structure must be a JSON object.")
        return normalize_resume_content(parsed)

    def build_normalized_content(self, existing_content: dict | None = None) -> dict:
        payload = self.cleaned_data.get("structured_payload")
        if not isinstance(payload, dict):
            payload = normalize_resume_content(existing_content or {})
        for k in BASICS_KEYS:
            payload["basics"][k] = (self.cleaned_data.get(k) or "").strip()
        return normalize_resume_content(payload)


class ResumeUploadForm(forms.Form):
    """Secure PDF/DOCX resume upload form."""

    title = forms.CharField(
        max_length=180,
        required=False,
        label="Resume title (optional)",
        widget=forms.TextInput(attrs={"placeholder": "e.g., Software Intern Resume 2026"}),
    )
    file = forms.FileField(
        label="Resume file (PDF or DOCX, max 10 MB)",
        widget=forms.ClearableFileInput(attrs={"accept": ".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"}),
    )


class ResumeAnalyzeForm(forms.Form):
    """Select AI provider/model and optional target job description for analysis."""

    provider = forms.ChoiceField(
        choices=AISettings.PROVIDER_CHOICES,
        label="AI Provider",
        widget=forms.Select(attrs={"data-provider-select": "true"}),
    )
    model = forms.ChoiceField(
        choices=all_model_choices,
        required=False,
        label="Model (verified working models)",
        help_text="Automatically updates when you switch between Gemini and Groq.",
        widget=forms.Select(attrs={"data-model-select": "true", "data-models-map": provider_models_json()}),
    )
    target_job_description = forms.CharField(
        required=False,
        label="Target Job Description (optional)",
        widget=forms.Textarea(
            attrs={
                "rows": 4,
                "placeholder": "Paste a target job description to evaluate role alignment and missing keywords.",
            }
        ),
    )

    def clean(self):
        cleaned = super().clean()
        provider = cleaned.get("provider")
        model = cleaned.get("model")
        if provider:
            cleaned["model"] = normalize_provider_model_pair(provider, model)
        return cleaned

