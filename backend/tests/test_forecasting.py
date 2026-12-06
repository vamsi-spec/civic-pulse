import pytest

from apps.forecasting.jobs import run_forecasts

pytestmark = pytest.mark.django_db


def test_skips_without_enough_history(world):
    assert run_forecasts() is None  # three complaints from two days ago


def test_forecast_endpoints_need_staff(world, login):
    assert login(world["citizen"]).get("/api/forecasts/").status_code == 403
    res = login(world["officer"]).get("/api/forecasts/")
    assert res.status_code == 200 and "source" in res.json()
