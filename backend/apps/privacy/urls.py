from django.urls import path

from . import views

urlpatterns = [
    path("my-data/", views.MyData.as_view(), name="privacy-my-data"),
    path("delete-account/", views.DeleteAccount.as_view(), name="privacy-delete-account"),
    path("requests/", views.Requests.as_view(), name="privacy-requests"),
    path("requests/<int:pk>/resolve/", views.ResolveRequest.as_view(), name="privacy-request-resolve"),
]
