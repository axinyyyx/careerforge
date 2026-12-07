from django import forms
from django.core.exceptions import ValidationError
from .models import Certification, Education, Experience, Project, Skill, UserProfile
from .services_bcethub import BCETHubInputError, extract_bcethub_username


class DateInput(forms.DateInput):
    input_type = "date"


class UserProfileForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150, required=False, label="First name")
    last_name = forms.CharField(max_length=150, required=False, label="Last name")
    email = forms.EmailField(required=False, label="Contact email")

    class Meta:
        model = UserProfile
        fields = [
            "headline",
            "phone",
            "location",
            "summary",
            "website",
            "github_url",
            "linkedin_url",
            "portfolio_url",
            "photo",
        ]
        widgets = {
            "summary": forms.Textarea(attrs={"rows": 4, "placeholder": "Concise factual summary of your background and focus."}),
            "headline": forms.TextInput(attrs={"placeholder": "e.g., Final-Year CS Student | Python & Django Developer"}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if user is not None:
            self.fields["first_name"].initial = user.first_name
            self.fields["last_name"].initial = user.last_name
            self.fields["email"].initial = user.email

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if photo and hasattr(photo, "size"):
            if photo.size > 2 * 1024 * 1024:
                raise ValidationError("Profile photo must be 2 MB or smaller.")
            content_type = getattr(photo, "content_type", "")
            if content_type and not content_type.startswith("image/"):
                raise ValidationError("Please upload a valid image file (PNG, JPG, or WEBP).")
        return photo

    def save(self, commit=True):
        profile = super().save(commit=False)
        if self.user is not None:
            self.user.first_name = self.cleaned_data.get("first_name", "").strip()
            self.user.last_name = self.cleaned_data.get("last_name", "").strip()
            email = self.cleaned_data.get("email", "").strip()
            if email:
                self.user.email = email
            if commit:
                self.user.save()
        if commit:
            profile.save()
        return profile


class EducationForm(forms.ModelForm):
    class Meta:
        model = Education
        fields = [
            "institution",
            "degree",
            "field_of_study",
            "location",
            "start_date",
            "end_date",
            "is_current",
            "grade",
            "description",
        ]
        widgets = {
            "start_date": DateInput(),
            "end_date": DateInput(),
            "description": forms.Textarea(attrs={"rows": 3}),
        }


class ExperienceForm(forms.ModelForm):
    class Meta:
        model = Experience
        fields = [
            "company",
            "role",
            "employment_type",
            "location",
            "start_date",
            "end_date",
            "is_current",
            "description",
            "achievements",
        ]
        widgets = {
            "start_date": DateInput(),
            "end_date": DateInput(),
            "description": forms.Textarea(attrs={"rows": 3}),
            "achievements": forms.Textarea(attrs={"rows": 3, "placeholder": "List factual responsibilities or outcomes (one per line)."}),
        }


class ProjectForm(forms.ModelForm):
    class Meta:
        model = Project
        fields = [
            "title",
            "role",
            "technologies",
            "project_url",
            "start_date",
            "end_date",
            "description",
            "outcomes",
        ]
        widgets = {
            "start_date": DateInput(),
            "end_date": DateInput(),
            "description": forms.Textarea(attrs={"rows": 3}),
            "outcomes": forms.Textarea(attrs={"rows": 2}),
        }


class SkillForm(forms.ModelForm):
    sort_order = forms.IntegerField(required=False, initial=0, min_value=0, widget=forms.HiddenInput())

    class Meta:
        model = Skill
        fields = ["name", "category", "proficiency", "sort_order"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "e.g., Python, Django, SQL"}),
            "category": forms.TextInput(attrs={"placeholder": "e.g., Backend, Tools, Languages"}),
        }

    def clean_sort_order(self):
        val = self.cleaned_data.get("sort_order")
        return 0 if val is None else val


class CertificationForm(forms.ModelForm):
    class Meta:
        model = Certification
        fields = ["name", "issuer", "issue_date", "expiry_date", "credential_url"]
        widgets = {
            "issue_date": DateInput(),
            "expiry_date": DateInput(),
        }


class BCETHubImportForm(forms.Form):
    """Form accepting either a BCETHub username or full BCETHub profile URL."""

    identifier = forms.CharField(
        max_length=255,
        label="BCETHub Username or Profile URL",
        help_text="Enter your BCETHub handle (e.g., rishabhsahill) or profile link (e.g., https://bcet.pythonanywhere.com/profile/rishabhsahill/).",
        widget=forms.TextInput(
            attrs={
                "placeholder": "rishabhsahill or https://bcet.pythonanywhere.com/profile/rishabhsahill/",
                "autocomplete": "off",
            }
        ),
    )

    def clean_identifier(self):
        raw = self.cleaned_data.get("identifier", "")
        try:
            return extract_bcethub_username(raw)
        except BCETHubInputError as exc:
            raise ValidationError(str(exc)) from exc
