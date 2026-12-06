from django.urls import path

from . import views

urlpatterns = [
    path("alerts/", views.AlertList.as_view(), name="alerts"),
    path("alerts/<str:code>/action/", views.AlertAction.as_view(), name="alert-action"),
    path("duplicates/", views.DuplicateList.as_view(), name="duplicates"),
    path("duplicates/<str:code>/review/", views.DuplicateReview.as_view(), name="duplicate-review"),
    path("hotspots/", views.HotspotView.as_view(), name="hotspots"),
    path("recurrences/", views.RecurrenceList.as_view(), name="recurrences"),
    path("recurrences/<str:code>/review/", views.RecurrenceReview.as_view(), name="recurrence-review"),
    path("intelligence/metrics/", views.ModelMetrics.as_view(), name="model-metrics"),
    path("intelligence/run/<str:name>/", views.RunJob.as_view(), name="run-job"),
]
