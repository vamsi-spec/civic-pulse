import pytest
from django.contrib.auth import get_user_model


@pytest.mark.django_db
def test_health_endpoint_reports_ok(client):
    res = client.get("/api/health/")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"


@pytest.mark.django_db
def test_api_docs_are_served(client):
    assert client.get("/api/schema/").status_code == 200
    assert client.get("/api/docs/").status_code == 200


@pytest.mark.django_db
def test_user_logs_in_with_email():
    User = get_user_model()
    user = User.objects.create_user(
        email="Test.Officer@CivicPulse.in", password="s3cret-pass", full_name="Test Officer"
    )
    assert user.email == "test.officer@civicpulse.in"
    assert user.role == User.Role.CITIZEN
    assert user.check_password("s3cret-pass")

    admin = User.objects.create_superuser(email="admin@civicpulse.in", password="s3cret-pass", full_name="Admin")
    assert admin.is_superuser and admin.role == User.Role.ADMIN
