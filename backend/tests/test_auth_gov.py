"""Government-style sign-in: visible captcha, citizen registration with a profile and an SMS code, the profile
gate, email confirmation, staff sign-in by mobile / employee ID / email with an SMS code to the registered mobile,
SMS step-up, optional Aadhaar through DigiLocker (mocked), and one stored form for phone numbers."""

import itertools
import re
from urllib.parse import parse_qs, urlparse

import pytest
from django.conf import settings as django_settings
from django.core import mail
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from apps.accounts import aadhaar, captcha
from apps.accounts.models import CitizenProfile, User
from apps.notifications import channels
from tests.conftest import PASSWORD

pytestmark = pytest.mark.django_db
_ips = itertools.count(1)


@pytest.fixture(autouse=True)
def _rates(settings, monkeypatch):
    rates = {"login": "10000/min", "otp": "10000/hour", "captcha": "10000/min"}
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": {
        **settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"], **rates}}
    for scope, rate in rates.items():  # ScopedRateThrottle binds the rates at import time
        monkeypatch.setitem(ScopedRateThrottle.THROTTLE_RATES, scope, rate)


@pytest.fixture
def seen(monkeypatch):
    """The characters drawn in each new captcha picture (what a person would read)."""
    texts, real = [], captcha._image

    def spy(text):
        texts.append(text)
        return real(text)

    monkeypatch.setattr(captcha, "_image", spy)
    return texts


def ip():
    n = next(_ips)
    return f"198.51.{100 + n // 250}.{n % 250 + 1}"  # a new address each time: no proof-of-work check needed


def otp(client, phone, **extra):
    return client.post("/api/auth/otp/", {"phone": phone, **extra}, format="json", HTTP_X_REAL_IP=ip())


PROFILE = {"name": "Lakshmi Devi", "gender": "female", "address": "12-5-48, Beach Road", "locality": "Siripuram",
           "pincode": "530003", "ward": 1, "email": "", "language": "te"}


def register(client, phone, profile=PROFILE, **extra):
    code = otp(client, phone).json()["devCode"]
    return client.post("/api/auth/otp/verify/", {"phone": phone, "code": code, "mode": "register",
                                                  "profile": profile,
                                                  "acceptPrivacy": django_settings.PRIVACY_NOTICE_VERSION, **extra},
                       format="json")


# ------------------------------------------------------------------ captcha
def test_captcha_has_a_picture_and_a_question(api, settings):
    settings.CAPTCHA_REQUIRED = True
    res = api.get("/api/auth/captcha/")
    body = res.json()
    assert res.status_code == 200 and res["Cache-Control"] == "no-store"
    assert body["image"].startswith("data:image/png;base64,") and "plus" in body["question"]
    assert body["required"] is True and body["expiresIn"] == 600


def test_forms_need_a_right_captcha(api, settings, seen):
    settings.CAPTCHA_REQUIRED = True
    missing = otp(api, "9848011111")
    assert missing.status_code == 400 and missing.json()["code"] == "captcha_required"
    assert isinstance(missing.json()["captcha"], dict) and missing.json()["captcha"]["id"]  # a fresh one, not text
    c = captcha.create()
    wrong = otp(api, "9848011111", captchaId=c["id"], captcha="WRONG")
    assert wrong.status_code == 400 and wrong.json()["code"] == "captcha_wrong"
    c = captcha.create()
    ok = otp(api, "9848011111", captchaId=c["id"], captcha=seen[-1].lower())  # case and spaces do not matter
    assert ok.status_code == 200 and ok.json()["sent"] is True


def test_the_text_question_works_and_each_captcha_works_once(api, settings, make_user):
    settings.CAPTCHA_REQUIRED = True
    numbers = {w: n for n, w in captcha.WORDS.items()}
    c = captcha.create()
    a, b = re.findall(r"is (\w+) plus (\w+)\?", c["question"])[0]
    staff = make_user("officer", phone="9848022221", staff_code="U101")
    first = api.post("/api/auth/login/", {"identifier": "U101", "password": PASSWORD, "captchaId": c["id"],
                                          "captcha": str(numbers[a] + numbers[b])}, format="json")
    assert first.status_code == 200, first.content
    again = APIClient().post("/api/auth/login/", {"identifier": staff.email, "password": PASSWORD,
                                                  "captchaId": c["id"], "captcha": str(numbers[a] + numbers[b])},
                             format="json")
    assert again.status_code == 400 and again.json()["code"] == "captcha_wrong"


def test_password_reset_asks_for_the_captcha_too(api, settings):
    settings.CAPTCHA_REQUIRED = True
    res = api.post("/api/auth/password/reset/", {"email": "someone@test.in"}, format="json")
    assert res.status_code == 400 and res.json()["code"] == "captcha_required"


# ------------------------------------------------------------------ citizen registration
def test_registration_checks_the_form_before_the_code_is_used(api, reference):
    phone = "9848033331"
    code = otp(api, phone).json()["devCode"]
    bad = api.post("/api/auth/otp/verify/", {"phone": phone, "code": code, "mode": "register",
                                             "profile": {"name": "L4kshmi", "gender": "x", "address": "a",
                                                         "pincode": "012345", "ward": 99}}, format="json")
    assert bad.status_code == 400
    assert set(bad.json()["profile"]) == {"name", "gender", "address", "pincode", "ward"}
    no_consent = api.post("/api/auth/otp/verify/", {"phone": phone, "code": code, "mode": "register",
                                                    "profile": PROFILE}, format="json")
    assert no_consent.status_code == 400
    ok = api.post("/api/auth/otp/verify/", {"phone": phone, "code": code, "mode": "register", "profile": PROFILE,
                                            "acceptPrivacy": django_settings.PRIVACY_NOTICE_VERSION}, format="json")
    assert ok.status_code == 200, ok.content  # the same code still works: the form was checked first
    assert ok.json()["profileRequired"] is False
    user = User.objects.get(phone="+919848033331")
    assert user.role == User.Role.CITIZEN and user.full_name == "Lakshmi Devi" and user.language == "te"
    assert user.phone_verified and user.privacy_version == django_settings.PRIVACY_NOTICE_VERSION
    p = user.citizen_profile
    assert (p.gender, p.pincode, p.ward.number, p.locality) == ("female", "530003", 1, "Siripuram")


def test_one_account_per_number_and_sign_in_needs_an_account(reference):
    assert register(APIClient(), "9848033332").status_code == 200
    twice = register(APIClient(), "98480 33332")
    assert twice.status_code == 409 and twice.json()["code"] == "already_registered"
    client = APIClient()
    code = otp(client, "9848033333").json()["devCode"]
    unknown = client.post("/api/auth/otp/verify/", {"phone": "9848033333", "code": code, "mode": "login"},
                          format="json")
    assert unknown.status_code == 404 and unknown.json()["code"] == "not_registered"
    assert not User.objects.filter(phone="+919848033333").exists()
    client = APIClient()
    code = otp(client, "+91 98480 33332").json()["devCode"]
    known = client.post("/api/auth/otp/verify/", {"phone": "9848033332", "code": code, "mode": "login"},
                        format="json")
    assert known.status_code == 200 and known.json()["profileRequired"] is False


def test_wrong_code_is_refused_before_saying_whether_the_number_is_registered(api):
    otp(api, "9848033334")
    res = api.post("/api/auth/otp/verify/", {"phone": "9848033334", "code": "000000", "mode": "login"},
                   format="json")
    assert res.status_code == 400 and "code" not in res.json()  # no "not_registered" without the right code


# ------------------------------------------------------------------ the profile gate and the profile page
def test_citizens_without_details_must_complete_them(make_user, login, settings, reference):
    settings.CITIZEN_PROFILE_REQUIRED = True
    citizen = login(make_user("citizen", phone="9848044441"))
    assert citizen.get("/api/auth/me/").json()["profileRequired"] is True
    blocked = citizen.get("/api/complaints/mine/")
    assert blocked.status_code == 403 and blocked.json()["code"] == "profile_required"
    page = citizen.get("/api/auth/profile/").json()
    assert page["complete"] is False and [w["number"] for w in page["wards"]] == [1, 2]
    assert {g["value"] for g in page["genders"]} == set(CitizenProfile.Gender.values)
    partial = citizen.put("/api/auth/profile/", {"name": "Ravi Kumar"}, format="json")
    assert partial.status_code == 400 and "address" in partial.json()  # all required fields at first
    done = citizen.put("/api/auth/profile/", {**PROFILE, "name": "Ravi Kumar", "gender": "male"}, format="json")
    assert done.status_code == 200 and done.json()["complete"] is True
    assert citizen.get("/api/complaints/mine/").status_code == 200
    later = citizen.put("/api/auth/profile/", {"locality": "MVP Colony"}, format="json")  # then one at a time
    assert later.status_code == 200 and later.json()["locality"] == "MVP Colony"


def test_staff_have_no_registration_profile(make_user, login, settings):
    settings.CITIZEN_PROFILE_REQUIRED = True
    officer = login(make_user("officer"))
    assert officer.get("/api/auth/me/").json()["profileRequired"] is False
    assert officer.get("/api/auth/profile/").status_code == 400


def test_email_is_confirmed_with_a_code(reference):
    client = APIClient()
    register(client, "9848044442")
    sent = client.post("/api/auth/profile/email/", {"email": "Lakshmi@Example.in"}, format="json")
    assert sent.status_code == 200 and sent.json()["email"] == "lakshmi@example.in"
    assert client.post("/api/auth/profile/email/verify/", {"code": "000000"}, format="json").status_code == 400
    ok = client.post("/api/auth/profile/email/verify/", {"code": sent.json()["devCode"]}, format="json")
    assert ok.status_code == 200 and ok.json()["emailVerified"] is True
    changed = client.put("/api/auth/profile/", {"email": "new@example.in"}, format="json")
    assert changed.json()["emailVerified"] is False  # a new address must be confirmed again


# ------------------------------------------------------------------ staff
def test_staff_sign_in_with_mobile_employee_id_or_email(make_user):
    staff = make_user("officer", phone="9848055551", staff_code="U024")
    make_user("citizen", phone="9848055552")
    for identifier in ("98480 55551", "+919848055551", "u024", staff.email.upper()):
        res = APIClient().post("/api/auth/login/", {"identifier": identifier, "password": PASSWORD}, format="json")
        assert res.status_code == 200, (identifier, res.content)
    citizen_phone = APIClient().post("/api/auth/login/", {"identifier": "9848055552", "password": PASSWORD},
                                     format="json")
    assert citizen_phone.status_code == 401  # citizens sign in with an SMS code, not a password


def test_staff_second_step_is_a_code_to_the_registered_mobile(settings, make_user):
    settings.STAFF_SMS_OTP = True
    make_user("officer", phone="9848066661", staff_code="U031")
    client = APIClient()
    first = client.post("/api/auth/login/", {"identifier": "U031", "password": PASSWORD}, format="json").json()
    assert first["mfaRequired"] is True and "sms" in first["methods"] and first["phone"].endswith("6661")
    assert client.get("/api/auth/me/").status_code in (401, 403)  # not signed in after the password alone
    sent = client.post("/api/auth/login/sms/", {"mfaTicket": first["mfaTicket"]}, format="json",
                       HTTP_X_REAL_IP=ip())
    assert sent.status_code == 200, sent.content
    wrong = client.post("/api/auth/login/mfa/", {"mfaTicket": first["mfaTicket"], "smsCode": "000000"}, format="json")
    assert wrong.status_code == 400
    ok = client.post("/api/auth/login/mfa/", {"mfaTicket": first["mfaTicket"], "smsCode": sent.json()["devCode"]},
                     format="json")
    assert ok.status_code == 200 and client.get("/api/auth/me/").status_code == 200
    reused = APIClient().post("/api/auth/login/mfa/",
                              {"mfaTicket": first["mfaTicket"], "smsCode": sent.json()["devCode"]}, format="json")
    assert reused.status_code == 400  # one code, one sign-in


def test_staff_sms_codes_do_not_work_as_citizen_codes(settings, make_user):
    settings.STAFF_SMS_OTP = True
    make_user("officer", phone="9848066662", staff_code="U032")
    client = APIClient()
    ticket = client.post("/api/auth/login/", {"identifier": "U032", "password": PASSWORD},
                         format="json").json()["mfaTicket"]
    code = client.post("/api/auth/login/sms/", {"mfaTicket": ticket}, format="json",
                       HTTP_X_REAL_IP=ip()).json()["devCode"]
    res = client.post("/api/auth/otp/verify/", {"phone": "9848066662", "code": code}, format="json")
    assert res.status_code == 400 and not User.objects.filter(role="citizen", phone="+919848066662").exists()


def test_staff_confirm_sensitive_actions_with_password_and_sms(settings, make_user):
    settings.STAFF_SMS_OTP = True
    make_user("officer", phone="9848066663", staff_code="U033")
    client = APIClient()
    ticket = client.post("/api/auth/login/", {"identifier": "U033", "password": PASSWORD},
                         format="json").json()["mfaTicket"]
    code = client.post("/api/auth/login/sms/", {"mfaTicket": ticket}, format="json",
                       HTTP_X_REAL_IP=ip()).json()["devCode"]
    assert client.post("/api/auth/login/mfa/", {"mfaTicket": ticket, "smsCode": code}, format="json").status_code == 200
    assert "sms" in client.get("/api/auth/reauth/").json()["methods"]
    sent = client.post("/api/auth/reauth/options/", {}, format="json", HTTP_X_REAL_IP=ip())
    assert sent.status_code == 200, sent.content
    bad = client.post("/api/auth/reauth/", {"password": PASSWORD, "smsCode": "000000"}, format="json")
    assert bad.status_code == 400
    sent = client.post("/api/auth/reauth/options/", {}, format="json", HTTP_X_REAL_IP=ip())
    ok = client.post("/api/auth/reauth/", {"password": PASSWORD, "smsCode": sent.json()["devCode"]}, format="json")
    assert ok.status_code == 200 and ok.json()["confirmedUntil"]


def test_staff_can_get_the_code_by_email(settings, make_user):
    settings.STAFF_EMAIL_OTP = True
    staff = make_user("officer", email="ravi.kumar@gvmc.test", phone="9848066664", staff_code="U034")
    client = APIClient()
    first = client.post("/api/auth/login/", {"identifier": "U034", "password": PASSWORD}, format="json").json()
    assert "email" in first["methods"] and first["email"] == "ra•••@gvmc.test"
    sent = client.post("/api/auth/login/sms/", {"mfaTicket": first["mfaTicket"], "channel": "email"},
                       format="json", HTTP_X_REAL_IP=ip())
    assert sent.status_code == 200 and sent.json()["channel"] == "email"
    code = sent.json()["devCode"]  # shown because the test mail server is not a real one
    assert len(mail.outbox) == 1 and mail.outbox[0].to == [staff.email] and code in mail.outbox[0].body
    ok = client.post("/api/auth/login/mfa/", {"mfaTicket": first["mfaTicket"], "smsCode": code}, format="json")
    assert ok.status_code == 200
    assert "email" in client.get("/api/auth/reauth/").json()["methods"]
    again = client.post("/api/auth/reauth/options/", {"method": "email"}, format="json", HTTP_X_REAL_IP=ip())
    confirm = client.post("/api/auth/reauth/", {"password": PASSWORD, "smsCode": again.json()["devCode"]},
                          format="json")
    assert confirm.status_code == 200
    stored = staff.messages.filter(template="otp_email")
    assert stored.count() == 2 and all(code not in m.body for m in stored)  # the outbox never keeps the code


def test_citizens_with_a_confirmed_email_get_the_code_there_too(reference):
    client = APIClient()
    register(client, "9848066665")
    sent = client.post("/api/auth/profile/email/", {"email": "lakshmi@example.in"}, format="json").json()
    client.post("/api/auth/profile/email/verify/", {"code": sent["devCode"]}, format="json")
    mail.outbox.clear()
    other = APIClient()
    code = otp(other, "9848066665").json()["devCode"]
    assert len(mail.outbox) == 1 and code in mail.outbox[0].body and mail.outbox[0].to == ["lakshmi@example.in"]
    otp(APIClient(), "9848066666")  # no account: no email
    assert len(mail.outbox) == 1


def test_only_listed_addresses_get_real_emails_while_testing(settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    settings.EMAIL_REAL_ADDRESSES = ("me@gmail.com", "@anits.edu.in")
    assert channels.real_email_to("me@gmail.com") and channels.real_email_to("guide@anits.edu.in")
    assert not channels.real_email_to("demo.admin@civicpulse.in")
    assert not channels.real_email_to("9848012345@phone.civicpulse.invalid")
    assert channels.send_email("demo.admin@civicpulse.in", "s", "b") == "console"  # logged, no mail server call
    settings.EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
    assert not channels.real_email_to("me@gmail.com")


# ------------------------------------------------------------------ Aadhaar through DigiLocker (optional)
@pytest.fixture
def digilocker(settings):
    settings.DIGILOCKER_CLIENT_ID = "gvmc-test"
    settings.DIGILOCKER_CLIENT_SECRET = "secret"
    settings.DIGILOCKER_REDIRECT_URI = "https://civicpulse.test/api/auth/aadhaar/callback/"
    settings.FRONTEND_URL = "https://civicpulse.test"


def test_aadhaar_is_off_without_partner_keys(reference):
    client = APIClient()
    register(client, "9848077771")
    assert client.get("/api/auth/aadhaar/").json()["enabled"] is False
    assert client.post("/api/auth/aadhaar/start/").status_code == 503


def test_aadhaar_verification_keeps_only_the_result(reference, digilocker, monkeypatch):
    client = APIClient()
    register(client, "9848077772")
    url = client.post("/api/auth/aadhaar/start/").json()["redirectUrl"]
    query = parse_qs(urlparse(url).query)
    assert query["code_challenge_method"] == ["S256"] and query["client_id"] == ["gvmc-test"]
    sent = {}

    def token(url, data):
        sent.update(data)
        return {"access_token": "t"}

    monkeypatch.setattr(aadhaar, "_post_form", token)
    monkeypatch.setattr(aadhaar, "_get_json", lambda url, tok: {
        "eaadhaar": "Y", "name": "DEVI LAKSHMI", "aadhaar": "xxxx-xxxx-1234"})
    back = APIClient().get("/api/auth/aadhaar/callback/", {"state": query["state"][0], "code": "abc"})
    assert back.status_code == 302 and back["Location"] == "https://civicpulse.test/app/account?aadhaar=ok"
    assert sent["code_verifier"]  # PKCE
    status = client.get("/api/auth/aadhaar/").json()
    assert status["verified"] is True and status["masked"] == "XXXX XXXX 1234" and status["nameMatches"] is True
    p = CitizenProfile.objects.get(user__phone="+919848077772")
    assert p.aadhaar_last4 == "1234"
    again = APIClient().get("/api/auth/aadhaar/callback/", {"state": query["state"][0], "code": "abc"})
    assert again["Location"].endswith("aadhaar=expired")  # each start works once


def test_digilocker_account_without_aadhaar_is_not_verified(reference, digilocker, monkeypatch):
    client = APIClient()
    register(client, "9848077773")
    state = parse_qs(urlparse(client.post("/api/auth/aadhaar/start/").json()["redirectUrl"]).query)["state"][0]
    monkeypatch.setattr(aadhaar, "_post_form", lambda url, data: {"access_token": "t"})
    monkeypatch.setattr(aadhaar, "_get_json", lambda url, tok: {"eaadhaar": "N", "name": "Lakshmi Devi"})
    back = APIClient().get("/api/auth/aadhaar/callback/", {"state": state, "code": "abc"})
    assert back["Location"].endswith("aadhaar=no-aadhaar")
    assert client.get("/api/auth/aadhaar/").json()["verified"] is False


# ------------------------------------------------------------------ phone numbers
@pytest.mark.parametrize("raw", ["9848088881", "098480 88881", "+91 98480-88881", "919848088881"])
def test_phone_numbers_are_stored_one_way(make_user, raw):
    assert make_user("officer", phone=raw).phone == "+919848088881"
