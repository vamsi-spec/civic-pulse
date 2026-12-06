from django.urls import path

from . import views

urlpatterns = [
    path("manifest/", views.Manifest.as_view(), name="dataset-manifest"),
    path("dictionary/", views.Dictionary.as_view(), name="dataset-dictionary"),
    path("export/", views.Export.as_view(), name="dataset-export"),
]
