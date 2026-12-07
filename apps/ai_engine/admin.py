from django.contrib import admin
from .models import AISettings


@admin.register(AISettings)
class AISettingsAdmin(admin.ModelAdmin):
    list_display = ("user", "default_provider", "default_model", "updated_at")
    list_filter = ("default_provider",)
    search_fields = ("user__username", "default_model")
    readonly_fields = ("created_at", "updated_at")
