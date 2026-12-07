from django.contrib import admin
from .models import JobMatch


@admin.register(JobMatch)
class JobMatchAdmin(admin.ModelAdmin):
    list_display = ("job_title", "company", "user", "status", "score", "provider", "created_at")
    list_filter = ("status", "provider")
    search_fields = ("job_title", "company", "user__username")
    readonly_fields = ("created_at", "updated_at")
