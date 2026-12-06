from django.urls import path

from . import views

urlpatterns = [
    path("kpis/", views.Kpis.as_view(), name="analytics-kpis"),
    path("trend/", views.Trend.as_view(), name="analytics-trend"),
    path("by-category/", views.ByCategory.as_view(), name="analytics-by-category"),
    path("by-ward/", views.ByWard.as_view(), name="analytics-by-ward"),
    path("by-department/", views.ByDepartment.as_view(), name="analytics-by-department"),
    path("actions/", views.RecommendedActions.as_view(), name="analytics-actions"),
    path("relationships/", views.Relationships.as_view(), name="analytics-relationships"),
    path("equity/", views.Equity.as_view(), name="analytics-equity"),
]
