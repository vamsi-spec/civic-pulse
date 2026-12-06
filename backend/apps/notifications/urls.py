from django.urls import path

from .views import NotificationList, NotificationRead, OutboxList, OutboxRetry, PreferenceView

urlpatterns = [
    path("", NotificationList.as_view(), name="notifications"),
    path("read/", NotificationRead.as_view(), name="notifications-read"),
    path("preferences/", PreferenceView.as_view(), name="notification-preferences"),
    path("outbox/", OutboxList.as_view(), name="outbox"),
    path("outbox/<int:pk>/retry/", OutboxRetry.as_view(), name="outbox-retry"),
]
