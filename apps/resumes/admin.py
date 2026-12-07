from django.contrib import admin
from .models import Resume, ResumeAnalysis, ResumeEnhancementSuggestion, ResumeVersion


@admin.register(Resume)
class ResumeAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "source_type", "selected_template", "status", "updated_at")
    list_filter = ("source_type", "selected_template", "status")
    search_fields = ("title", "user__username", "user__email")
    readonly_fields = ("created_at", "updated_at")


@admin.register(ResumeVersion)
class ResumeVersionAdmin(admin.ModelAdmin):
    list_display = ("resume", "version_number", "change_summary", "created_at")
    search_fields = ("resume__title", "change_summary", "resume__user__username")
    readonly_fields = ("created_at",)


@admin.register(ResumeAnalysis)
class ResumeAnalysisAdmin(admin.ModelAdmin):
    list_display = ("resume", "user", "status", "overall_score", "provider", "model", "created_at")
    list_filter = ("status", "provider")
    search_fields = ("resume__title", "user__username", "error_category")
    readonly_fields = ("created_at", "updated_at")


@admin.register(ResumeEnhancementSuggestion)
class ResumeEnhancementSuggestionAdmin(admin.ModelAdmin):
    list_display = ("resume", "user", "source_section", "status", "provider", "created_at")
    list_filter = ("status", "provider")
    search_fields = ("resume__title", "user__username", "source_section")
    readonly_fields = ("created_at", "updated_at")
