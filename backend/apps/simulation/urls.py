from django.urls import path

from . import views

urlpatterns = [
    path("run/", views.RunSimulation.as_view(), name="simulation-run"),
    path("policies/", views.SimulationPolicies.as_view(), name="simulation-policies"),
]
