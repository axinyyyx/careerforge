import uuid
from pathlib import Path
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


def resume_source_upload_path(instance, filename: str) -> str:
    """Generate a safe server-side filename for private uploaded resumes."""
    ext = Path(filename).suffix.lower()
    if ext not in {".pdf", ".docx"}:
        ext = ".bin"
    return f"private/resumes/user_{instance.user_id}/{uuid.uuid4().hex}{ext}"


class Resume(models.Model):
    """User-owned resume holding structured content and optional source upload."""

    SOURCE_PROFILE = "from_profile"
    SOURCE_PDF = "uploaded_pdf"
    SOURCE_DOCX = "uploaded_docx"
    SOURCE_MANUAL = "manual"

    SOURCE_CHOICES = [
        (SOURCE_PROFILE, "Built from Profile"),
        (SOURCE_PDF, "Uploaded PDF"),
        (SOURCE_DOCX, "Uploaded DOCX"),
        (SOURCE_MANUAL, "Manual Entry"),
    ]

    TEMPLATE_MODERN_MINIMAL = "modern_minimal"
    TEMPLATE_PROFESSIONAL = "professional"
    TEMPLATE_DEVELOPER = "developer"
    TEMPLATE_ACADEMIC = "academic"
    TEMPLATE_CREATIVE = "creative"
    TEMPLATE_CLASSIC = "classic"

    TEMPLATE_CHOICES = [
        (TEMPLATE_MODERN_MINIMAL, "Modern Minimal"),
        (TEMPLATE_PROFESSIONAL, "Professional"),
        (TEMPLATE_DEVELOPER, "Developer"),
        (TEMPLATE_ACADEMIC, "Academic"),
        (TEMPLATE_CREATIVE, "Creative"),
        (TEMPLATE_CLASSIC, "Classic"),
    ]

    STATUS_DRAFT = "draft"
    STATUS_ACTIVE = "active"
    STATUS_ARCHIVED = "archived"

    STATUS_CHOICES = [
        (STATUS_DRAFT, "Draft"),
        (STATUS_ACTIVE, "Active"),
        (STATUS_ARCHIVED, "Archived"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="resumes",
    )
    title = models.CharField(max_length=180)
    source_type = models.CharField(max_length=24, choices=SOURCE_CHOICES, default=SOURCE_PROFILE)
    source_file = models.FileField(upload_to=resume_source_upload_path, blank=True, null=True)
    extracted_raw_text = models.TextField(blank=True)
    structured_content = models.JSONField(default=dict, blank=True)
    selected_template = models.CharField(
        max_length=32,
        choices=TEMPLATE_CHOICES,
        default=TEMPLATE_MODERN_MINIMAL,
    )
    section_order = models.JSONField(default=list, blank=True)
    accent_color = models.CharField(max_length=20, blank=True, default="#356b8c")
    font_choice = models.CharField(max_length=32, blank=True, default="sans")
    include_photo = models.BooleanField(default=False)
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-id"]

    def __str__(self) -> str:
        return f"{self.title} ({self.user.username})"


class ResumeVersion(models.Model):
    """Immutable snapshot of a resume's structured content for safe restore."""

    resume = models.ForeignKey(
        Resume,
        on_delete=models.CASCADE,
        related_name="versions",
    )
    version_number = models.PositiveIntegerField()
    content_snapshot = models.JSONField(default=dict)
    change_summary = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-version_number", "-created_at"]
        unique_together = ("resume", "version_number")

    def __str__(self) -> str:
        return f"{self.resume.title} v{self.version_number}"


class ResumeAnalysis(models.Model):
    """Persisted AI analysis record for a user-owned resume."""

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
        related_name="resume_analyses",
    )
    resume = models.ForeignKey(
        Resume,
        on_delete=models.CASCADE,
        related_name="analyses",
    )
    target_job_description = models.TextField(blank=True)
    extracted_text = models.TextField(blank=True)
    overall_score = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    category_scores = models.JSONField(default=dict, blank=True)
    findings = models.JSONField(default=dict, blank=True)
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
        return f"Analysis({self.resume.title}, {self.status})"


class ResumeEnhancementSuggestion(models.Model):
    """Reviewable before/after rewrite suggestion owned by a user."""

    STATUS_PENDING = "pending"
    STATUS_ACCEPTED = "accepted"
    STATUS_REJECTED = "rejected"

    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending Review"),
        (STATUS_ACCEPTED, "Accepted & Applied"),
        (STATUS_REJECTED, "Rejected"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="resume_suggestions",
    )
    resume = models.ForeignKey(
        Resume,
        on_delete=models.CASCADE,
        related_name="suggestions",
    )
    source_section = models.CharField(max_length=80)
    original_text = models.TextField()
    suggested_text = models.TextField()
    edited_text = models.TextField(blank=True)
    reason = models.TextField(blank=True)
    metric_question = models.TextField(blank=True)
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default=STATUS_PENDING)
    provider = models.CharField(max_length=32, blank=True)
    model = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "id"]

    def __str__(self) -> str:
        return f"Suggestion({self.resume.title}, {self.source_section}, {self.status})"

