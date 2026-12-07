from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class LinkedInProfile(models.Model):
    """User-owned manual or PDF-imported LinkedIn profile snapshot."""

    SOURCE_MANUAL = "manual"
    SOURCE_PDF = "exported_pdf"
    SOURCE_PROFILE = "from_profile"

    SOURCE_CHOICES = [
        (SOURCE_MANUAL, "Manual Entry"),
        (SOURCE_PDF, "Exported LinkedIn PDF"),
        (SOURCE_PROFILE, "Pre-filled from Career Profile"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="linkedin_profiles",
    )
    target_role = models.CharField(max_length=160, blank=True)
    headline = models.CharField(max_length=240, blank=True)
    about = models.TextField(blank=True)
    experience = models.JSONField(default=list, blank=True)
    education = models.JSONField(default=list, blank=True)
    skills = models.JSONField(default=list, blank=True)
    projects = models.JSONField(default=list, blank=True)
    raw_imported_text = models.TextField(blank=True)
    source_type = models.CharField(max_length=24, choices=SOURCE_CHOICES, default=SOURCE_MANUAL)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-id"]

    def __str__(self) -> str:
        return f"LinkedInProfile({self.user.username}: {self.target_role or 'General'})"


class LinkedInAnalysis(models.Model):
    """Persisted AI optimization suggestions for a LinkedInProfile."""

    STATUS_PENDING = "pending"
    STATUS_COMPLETED = "completed"
    STATUS_FAILED = "failed"

    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_FAILED, "Failed"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="linkedin_analyses",
    )
    profile = models.ForeignKey(
        LinkedInProfile,
        on_delete=models.CASCADE,
        related_name="analyses",
    )
    score = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    findings = models.JSONField(default=dict, blank=True)
    suggestions = models.JSONField(default=dict, blank=True)
    provider = models.CharField(max_length=32, blank=True)
    model = models.CharField(max_length=120, blank=True)
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default=STATUS_PENDING)
    error_category = models.CharField(max_length=60, blank=True)
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"LinkedInAnalysis({self.profile_id}, {self.status})"
