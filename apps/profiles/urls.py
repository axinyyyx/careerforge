from django.urls import path
from . import views

urlpatterns = [
    path("", views.profile_detail_view, name="profile_detail"),
    path("edit/", views.profile_edit_view, name="profile_edit"),
    path("photo/", views.profile_photo_view, name="profile_photo"),
    path("import-bcethub/", views.bcethub_import_view, name="bcethub_import"),
    path("education/add/", views.education_add_view, name="education_add"),
    path("education/<int:pk>/edit/", views.education_edit_view, name="education_edit"),
    path("education/<int:pk>/delete/", views.education_delete_view, name="education_delete"),
    path("experience/add/", views.experience_add_view, name="experience_add"),
    path("experience/<int:pk>/edit/", views.experience_edit_view, name="experience_edit"),
    path("experience/<int:pk>/delete/", views.experience_delete_view, name="experience_delete"),
    path("projects/add/", views.project_add_view, name="project_add"),
    path("projects/<int:pk>/edit/", views.project_edit_view, name="project_edit"),
    path("projects/<int:pk>/delete/", views.project_delete_view, name="project_delete"),
    path("skills/add/", views.skill_add_view, name="skill_add"),
    path("skills/<int:pk>/delete/", views.skill_delete_view, name="skill_delete"),
    path("certifications/add/", views.certification_add_view, name="certification_add"),
    path("certifications/<int:pk>/edit/", views.certification_edit_view, name="certification_edit"),
    path("certifications/<int:pk>/delete/", views.certification_delete_view, name="certification_delete"),
]
