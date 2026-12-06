from django.urls import path

from . import views

urlpatterns = [
    path("", views.Imports.as_view(), name="imports"),
    path("<str:code>/", views.ImportDetail.as_view(), name="import-detail"),
    path("<str:code>/commit/", views.ImportCommit.as_view(), name="import-commit"),
]
