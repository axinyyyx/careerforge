import uuid
from pathlib import Path
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


def user_photo_upload_path(instance, filename: str) -> str:
    """Generate a safe server-side filename for private profile photos."""
    ext = Path(filename).suffix.lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        ext = ".png"
    return f"private/photos/user_{instance.user_id}/{uuid.uuid4().hex}{ext}"


class TimeStampedModel(models.Model):
    """Abstract base providing creation and modification timestamps."""

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class UserProfile(TimeStampedModel):
    """Core user-owned career identity and onboarding state."""

    ONBOARDING_PENDING = "pending"
    ONBOARDING_EXISTING = "existing_resume"
    ONBOARDING_SCRATCH = "build_from_scratch"
    ONBOARDING_COMPLETED = "completed"
    ONBOARDING_SKIPPED = "skipped"

    ONBOARDING_CHOICES = [
        (ONBOARDING_PENDING, "Not started"),
        (ONBOARDING_EXISTING, "Upload existing resume"),
        (ONBOARDING_SCRATCH, "Build from scratch"),
        (ONBOARDING_COMPLETED, "Completed"),
        (ONBOARDING_SKIPPED, "Skipped for now"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    photo = models.ImageField(upload_to=user_photo_upload_path, blank=True, null=True)
    phone = models.CharField(max_length=40, blank=True)
    location = models.CharField(max_length=120, blank=True)
    headline = models.CharField(max_length=180, blank=True)
    summary = models.TextField(blank=True)
    website = models.URLField(blank=True)
    github_url = models.URLField(blank=True)
    linkedin_url = models.URLField(blank=True)
    portfolio_url = models.URLField(blank=True)
    onboarding_status = models.CharField(
        max_length=32,
        choices=ONBOARDING_CHOICES,
        default=ONBOARDING_PENDING,
    )

    def __str__(self) -> str:
        return f"Profile({self.user.username})"


class Education(TimeStampedModel):
    """Academic education record owned by a user."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="educations",
    )
    institution = models.CharField(max_length=180)
    degree = models.CharField(max_length=140)
    field_of_study = models.CharField(max_length=140, blank=True)
    location = models.CharField(max_length=120, blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    is_current = models.BooleanField(default=False)
    grade = models.CharField(max_length=60, blank=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["-is_current", "-end_date", "-start_date", "-id"]

    def clean(self):
        if self.start_date and self.end_date and not self.is_current and self.end_date < self.start_date:
            raise ValidationError("End date cannot be earlier than start date.")

    def __str__(self) -> str:
        return f"{self.degree} at {self.institution}"


class Experience(TimeStampedModel):
    """Work, internship, or leadership experience owned by a user."""

    EMPLOYMENT_CHOICES = [
        ("", "Select type (optional)"),
        ("full_time", "Full-time"),
        ("part_time", "Part-time"),
        ("internship", "Internship"),
        ("contract", "Contract"),
        ("freelance", "Freelance"),
        ("volunteer", "Volunteer"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="experiences",
    )
    company = models.CharField(max_length=180)
    role = models.CharField(max_length=160)
    employment_type = models.CharField(max_length=40, choices=EMPLOYMENT_CHOICES, blank=True)
    location = models.CharField(max_length=120, blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    is_current = models.BooleanField(default=False)
    description = models.TextField(blank=True)
    achievements = models.TextField(blank=True)

    class Meta:
        ordering = ["-is_current", "-end_date", "-start_date", "-id"]

    def clean(self):
        if self.start_date and self.end_date and not self.is_current and self.end_date < self.start_date:
            raise ValidationError("End date cannot be earlier than start date.")

    def __str__(self) -> str:
        return f"{self.role} at {self.company}"


class Project(TimeStampedModel):
    """Academic, open-source, or personal project owned by a user."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="projects",
    )
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    technologies = models.CharField(max_length=255, blank=True)
    role = models.CharField(max_length=120, blank=True)
    project_url = models.URLField(blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    outcomes = models.TextField(blank=True)

    class Meta:
        ordering = ["-end_date", "-start_date", "-id"]

    def clean(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError("End date cannot be earlier than start date.")

    def __str__(self) -> str:
        return self.title


class Skill(TimeStampedModel):
    """Individual skill owned by a user (never globally unique)."""

    PROFICIENCY_CHOICES = [
        ("", "Optional proficiency"),
        ("beginner", "Beginner"),
        ("intermediate", "Intermediate"),
        ("advanced", "Advanced"),
        ("expert", "Expert"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="skills",
    )
    name = models.CharField(max_length=100)
    category = models.CharField(max_length=80, blank=True, default="Technical")
    proficiency = models.CharField(max_length=40, choices=PROFICIENCY_CHOICES, blank=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "category", "name", "id"]

    def __str__(self) -> str:
        return self.name


class Certification(TimeStampedModel):
    """Certification or license owned by a user."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="certifications",
    )
    name = models.CharField(max_length=180)
    issuer = models.CharField(max_length=160, blank=True)
    issue_date = models.DateField(null=True, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    credential_url = models.URLField(blank=True)

    class Meta:
        ordering = ["-issue_date", "-id"]

    def clean(self):
        if self.issue_date and self.expiry_date and self.expiry_date < self.issue_date:
            raise ValidationError("Expiry date cannot be earlier than issue date.")

    def __str__(self) -> str:
        return self.name
