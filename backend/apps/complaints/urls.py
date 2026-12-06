from django.urls import path
from rest_framework.routers import SimpleRouter

from .evidence_views import EvidenceDecision, EvidenceView
from .views import ComplaintViewSet

router = SimpleRouter()
router.register("complaints", ComplaintViewSet, basename="complaint")
urlpatterns = [
    path("evidence/", EvidenceView.as_view(), name="evidence"),
    path("evidence/<str:code>/decision/", EvidenceDecision.as_view(), name="evidence-decision"),
    *router.urls,
]
