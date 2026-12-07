from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError

User = get_user_model()


class SignUpForm(UserCreationForm):
    """Registration form capturing name, email, username, and password."""

    first_name = forms.CharField(max_length=150, required=True, label="First name")
    last_name = forms.CharField(max_length=150, required=False, label="Last name")
    email = forms.EmailField(required=True, label="Email address")

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "email")

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account with this email address already exists.")
        return email


class AccountUpdateForm(forms.ModelForm):
    """Update basic account identity fields."""

    email = forms.EmailField(required=True, label="Email address")

    class Meta:
        model = User
        fields = ("first_name", "last_name", "email")

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise ValidationError("Another account already uses this email address.")
        return email


class AccountDeleteConfirmForm(forms.Form):
    """Explicit confirmation form before deleting an account and all user data."""

    confirm_phrase = forms.CharField(
        label='Type "DELETE" to confirm',
        help_text="This permanently removes your profile, resumes, analyses, and uploaded files.",
    )
    password = forms.CharField(
        label="Current password",
        widget=forms.PasswordInput(),
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_confirm_phrase(self):
        val = self.cleaned_data.get("confirm_phrase", "").strip()
        if val != "DELETE":
            raise ValidationError('Please type "DELETE" in uppercase to confirm account deletion.')
        return val

    def clean_password(self):
        password = self.cleaned_data.get("password", "")
        if self.user is not None and not self.user.check_password(password):
            raise ValidationError("Incorrect password.")
        return password
