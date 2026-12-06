import pytest

from tests.conftest import PASSWORD


@pytest.fixture
def api(token_api):
    """These tests check token behaviour (machine clients): no cookie session, tokens in the sign-in answer."""
    return token_api

pytestmark = pytest.mark.django_db


def test_login_returns_tokens_and_profile(api, make_user, reference):
    user = make_user("field", email="field@test.in", department=reference["drainage"], full_name="B. Suresh Kumar")
    res = api.post("/api/auth/login/", {"email": "FIELD@test.in ", "password": PASSWORD}, format="json")
    assert res.status_code == 200
    body = res.json()
    assert body["access"] and body["refresh"]
    assert body["user"]["role"] == "field"
    assert body["user"]["department"] == "drainage"
    assert body["user"]["name"] == user.full_name
    assert body["user"]["initials"] == "SK"


def test_wrong_password_is_rejected(api, make_user):
    make_user("officer", email="o@test.in")
    res = api.post("/api/auth/login/", {"email": "o@test.in", "password": "nope"}, format="json")
    assert res.status_code == 401


def test_inactive_user_cannot_log_in(api, make_user):
    make_user("officer", email="gone@test.in", is_active=False)
    res = api.post("/api/auth/login/", {"email": "gone@test.in", "password": PASSWORD}, format="json")
    assert res.status_code == 401


def test_me_needs_a_token(api):
    assert api.get("/api/auth/me/").status_code == 401


def test_me_shows_role_and_wards(make_user, login, reference):
    from apps.geo.models import Ward

    officer = make_user("officer")
    officer.wards.set(Ward.objects.all())
    res = login(officer).get("/api/auth/me/")
    assert res.status_code == 200
    assert res.json()["role"] == "officer"
    assert res.json()["wards"] == [1, 2]


def test_refresh_gives_a_new_access_token(api, make_user):
    user = make_user("reviewer")
    tokens = api.post("/api/auth/login/", {"email": user.email, "password": PASSWORD}, format="json").json()
    res = api.post("/api/auth/refresh/", {"refresh": tokens["refresh"]}, format="json")
    assert res.status_code == 200 and res.json()["access"]


def test_login_is_rate_limited(api, make_user, settings):
    make_user("officer", email="o@test.in")
    codes = [api.post("/api/auth/login/", {"email": "o@test.in", "password": "bad"}, format="json").status_code
             for _ in range(25)]
    assert 429 in codes
