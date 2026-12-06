"""B8.3: production settings refuse unsafe values and switch on the HTTPS protections."""

import importlib
import sys

import pytest

GOOD_KEY = "k" * 50


def load_prod(monkeypatch, **env):
    for k, v in {"DJANGO_SECRET_KEY": GOOD_KEY, "DJANGO_ALLOWED_HOSTS": "civicpulse.example.org", **env}.items():
        if v is None:
            monkeypatch.delenv(k, raising=False)
        else:
            monkeypatch.setenv(k, v)
    sys.modules.pop("civicpulse.settings.prod", None)
    return importlib.import_module("civicpulse.settings.prod")


def test_production_settings_over_https(monkeypatch):
    prod = load_prod(monkeypatch, HTTPS="1")
    assert prod.DEBUG is False and prod.SESSION_COOKIE_SECURE and prod.SECURE_HSTS_SECONDS > 0
    assert prod.CSRF_TRUSTED_ORIGINS == ["https://civicpulse.example.org"]
    assert "localhost" in prod.ALLOWED_HOSTS  # container health check


def test_production_settings_plain_http(monkeypatch):
    prod = load_prod(monkeypatch, HTTPS="0")
    assert not prod.SESSION_COOKIE_SECURE and prod.CSRF_TRUSTED_ORIGINS == ["http://civicpulse.example.org"]


@pytest.mark.parametrize("env", [{"DJANGO_SECRET_KEY": "change-me"}, {"DJANGO_SECRET_KEY": "short"},
                                 {"DJANGO_ALLOWED_HOSTS": ""}])
def test_production_settings_refuse_unsafe_values(monkeypatch, env):
    with pytest.raises(RuntimeError):
        load_prod(monkeypatch, **env)


def test_export_docs_writes_schema_endpoints_and_er_diagram(tmp_path):
    from django.core.management import call_command

    call_command("export_docs", out=str(tmp_path))
    endpoints = (tmp_path / "api-endpoints.md").read_text(encoding="utf-8")
    er = (tmp_path / "er-diagram.md").read_text(encoding="utf-8")
    assert "openapi" in (tmp_path / "openapi.yaml").read_text(encoding="utf-8")[:200]
    assert "/api/complaints/" in endpoints and "/api/imports/" in endpoints
    assert "erDiagram" in er and 'Complaint }o--|| Ward : "ward"' in er and "ImportRow" in er


def test_production_server_defaults_to_production_mode(monkeypatch):
    prod = load_prod(monkeypatch, APP_MODE=None, DEMO_CLOCK="1")
    assert prod.APP_MODE == "production" and prod.DEMO_CLOCK is False  # the demo clock can never run in production


def test_demo_environment_on_production_settings(monkeypatch):
    prod = load_prod(monkeypatch, APP_MODE="demo", DEMO_CLOCK="1")
    assert prod.APP_MODE == "demo" and prod.DEMO_CLOCK is True


def test_unknown_app_mode_is_refused(monkeypatch):
    with pytest.raises(RuntimeError):
        load_prod(monkeypatch, APP_MODE="staging")
