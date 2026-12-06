from django.urls import path

from . import views

urlpatterns = [
    path("", views.Forecasts.as_view(), name="forecasts"),
    path("evaluation/", views.ForecastEvaluation.as_view(), name="forecast-evaluation"),
    path("wards/<int:number>/", views.WardForecast.as_view(), name="ward-forecast"),
]
