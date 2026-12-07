from django.contrib import admin
from .models import Certification, Education, Experience, Project, Skill, UserProfile


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "headline", "location", "onboarding_status", "updated_at")
    list_filter = ("onboarding_status",)
    search_fields = ("user__username", "user__email", "user__first_name", "user__last_name", "headline", "location")
    readonly_fields = ("created_at", "updated_at")


@admin.register(Education)
class EducationAdmin(admin.ModelAdmin):
    list_display = ("degree", "institution", "field_of_study", "user", "start_date", "end_date", "is_current")
    list_filter = ("is_current",)
    search_fields = ("institution", "degree", "field_of_study", "user__username")


@admin.register(Experience)
class ExperienceAdmin(admin.ModelAdmin):
    list_display = ("role", "company", "employment_type", "user", "start_date", "end_date", "is_current")
    list_filter = ("employment_type", "is_current")
    search_fields = ("company", "role", "user__username")


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("title", "role", "user", "start_date", "end_date")
    search_fields = ("title", "technologies", "role", "user__username")


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "proficiency", "user", "sort_order")
    list_filter = ("category", "proficiency")
    search_fields = ("name", "category", "user__username")


@admin.register(Certification)
class CertificationAdmin(admin.ModelAdmin):
    list_display = ("name", "issuer", "user", "issue_date", "expiry_date")
    search_fields = ("name", "issuer", "user__username")
