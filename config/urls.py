"""Root URL configuration for CareerForge AI."""
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("apps.accounts.urls")),
    path("profile/", include("apps.profiles.urls")),
    path("resumes/", include("apps.resumes.urls")),
    path("linkedin/", include("apps.linkedin.urls")),
    path("jobs/", include("apps.jobs.urls")),
    path("settings/ai/", include("apps.ai_engine.urls")),
]

handler400 = "apps.accounts.errors.bad_request_view"
handler403 = "apps.accounts.errors.permission_denied_view"
handler404 = "apps.accounts.errors.page_not_found_view"
handler500 = "apps.accounts.errors.server_error_view"
