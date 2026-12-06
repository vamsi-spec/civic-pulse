"""All /api/ routes. Each phase adds its own lines here."""

from apps.analytics.public import PublicSummary
from apps.analytics.reports_views import SlaReportView
from apps.forecasting import ml_views
from apps.geo import views as geo
from django.urls import include, path

from apps.accounts.approvals import ApprovalDecision, ApprovalList
from apps.accounts.session_views import StaffSessionsView, StaffSignOutView
from apps.accounts.views import AccessReview, StaffDetail, StaffList, StaffReassignJobs, StaffResetMfa, StaffSetupLink
from apps.core import views as core
from apps.privacy.views import Consent as PrivacyConsent
from apps.privacy.views import PrivacyInfo

urlpatterns = [
    path("auth/privacy/", PrivacyConsent.as_view(), name="privacy-consent"),
    path("auth/", include("apps.accounts.urls")),
    # reference data
    path("categories/", core.CategoryList.as_view(), name="categories"),
    path("departments/", core.DepartmentList.as_view(), name="departments"),
    path("config/", core.ConfigView.as_view(), name="config"),
    path("meta/", core.MetaView.as_view(), name="meta"),
    path("public/summary/", PublicSummary.as_view(), name="public-summary"),
    path("public/privacy/", PrivacyInfo.as_view(), name="public-privacy"),
    path("privacy/", include("apps.privacy.urls")),
    path("wards/", geo.WardList.as_view(), name="wards"),
    path("wards/geojson/", geo.WardGeoJSON.as_view(), name="wards-geojson"),
    path("weather/", geo.WeatherList.as_view(), name="weather"),
    # complaints and administration (B3)
    path("", include("apps.complaints.urls")),
    path("audit/", core.AuditLogList.as_view(), name="audit"),
    path("users/", StaffList.as_view(), name="users"),
    path("users/access-review/", AccessReview.as_view(), name="user-access-review"),  # auth plan A6
    path("users/approvals/", ApprovalList.as_view(), name="user-approvals"),  # auth plan A4 (before staff codes)
    path("users/approvals/<int:pk>/", ApprovalDecision.as_view(), name="user-approval-decision"),
    path("users/<str:staff_code>/", StaffDetail.as_view(), name="user-detail"),
    path("users/<str:staff_code>/setup-link/", StaffSetupLink.as_view(), name="user-setup-link"),
    path("users/<str:staff_code>/reset-mfa/", StaffResetMfa.as_view(), name="user-reset-mfa"),
    path("users/<str:staff_code>/sessions/", StaffSessionsView.as_view(), name="user-sessions"),  # auth plan A5
    path("users/<str:staff_code>/sign-out/", StaffSignOutView.as_view(), name="user-sign-out"),
    path("users/<str:staff_code>/reassign-jobs/", StaffReassignJobs.as_view(), name="user-reassign-jobs"),
    # analytics and intelligence (B4)
    path("analytics/", include("apps.analytics.urls")),
    path("", include("apps.intelligence.urls")),
    # forecasting (B6)
    path("forecasts/", include("apps.forecasting.urls")),
    # machine learning (B6.4)
    path("ml/classify/", ml_views.Classify.as_view(), name="ml-classify"),
    path("ml/evaluation/", ml_views.Evaluation.as_view(), name="ml-evaluation"),
    path("complaints/<str:code>/sla-risk/", ml_views.SlaRisk.as_view(), name="sla-risk"),
    # planning (B7)
    path("simulation/", include("apps.simulation.urls")),
    # administration and dataset (B7.3–7.4)
    path("imports/", include("apps.ingestion.urls")),
    path("dataset/", include("apps.dataset.urls")),
    path("demo/reset/", core.DemoReset.as_view(), name="demo-reset"),
    # production workflow (P3)
    path("notifications/", include("apps.notifications.urls")),
    path("reports/sla/", SlaReportView.as_view(), name="report-sla"),
]
