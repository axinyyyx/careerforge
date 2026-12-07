from django.contrib import admin
from .models import LinkedInAnalysis, LinkedInProfile


@admin.register(LinkedInProfile)
class LinkedInProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "target_role", "headline", "source_type", "updated_at")
    list_filter = ("source_type",)
    search_fields = ("user__username", "target_role", "headline")
    readonly_fields = ("created_at", "updated_at")


@admin.register(LinkedInAnalysis)
class LinkedInAnalysisAdmin(admin.ModelAdmin):
    list_display = ("profile", "user", "status", "score", "provider", "created_at")
    list_filter = ("status", "provider")
    search_fields = ("profile__target_role", "user__username")
    readonly_fields = ("created_at", "updated_at")
