from django.urls import path
from . import views

urlpatterns = [
    path("", views.linkedin_profile_view, name="linkedin_profile"),
    path("import/", views.linkedin_import_view, name="linkedin_import"),
    path("<int:pk>/analyze/", views.linkedin_analyze_view, name="linkedin_analyze"),
    path("analyses/<int:pk>/", views.linkedin_analysis_detail_view, name="linkedin_analysis_detail"),
]
