from django.urls import path
from . import views

urlpatterns = [
    path("", views.job_match_history_view, name="job_match_history"),
    path("match/", views.job_match_create_view, name="job_match_create"),
    path("<int:pk>/", views.job_match_detail_view, name="job_match_detail"),
]
