from django.urls import path
from . import views

urlpatterns = [
    path("", views.resume_list_view, name="resume_list"),
    path("create/", views.resume_create_view, name="resume_create"),
    path("upload/", views.resume_upload_view, name="resume_upload"),
    path("analyses/", views.analysis_history_view, name="analysis_history"),
    path("analyses/<int:pk>/", views.analysis_detail_view, name="analysis_detail"),
    path("analyses/<int:pk>/retry/", views.analysis_retry_view, name="analysis_retry"),
    path("analyses/<int:pk>/improve/", views.analysis_improve_resume_view, name="analysis_improve_resume"),
    path("<int:pk>/", views.resume_detail_view, name="resume_detail"),
    path("<int:pk>/edit/", views.resume_edit_view, name="resume_edit"),
    path("<int:pk>/delete/", views.resume_delete_view, name="resume_delete"),
    path("<int:pk>/versions/<int:version_pk>/restore/", views.resume_version_restore_view, name="resume_version_restore"),
    path("<int:pk>/preview/", views.resume_preview_view, name="resume_preview"),
    path("<int:pk>/templates/", views.resume_templates_view, name="resume_templates"),
    path("<int:pk>/enhance/", views.resume_enhance_view, name="resume_enhance"),
    path("<int:pk>/enhance/<int:suggestion_pk>/accept/", views.suggestion_accept_view, name="suggestion_accept"),
    path("<int:pk>/enhance/<int:suggestion_pk>/reject/", views.suggestion_reject_view, name="suggestion_reject"),
    path("<int:pk>/export/pdf/", views.resume_download_pdf_view, name="resume_download_pdf"),
    path("<int:pk>/export/docx/", views.resume_download_docx_view, name="resume_download_docx"),
    path("<int:pk>/analyze/", views.resume_analyze_view, name="resume_analyze"),
]
