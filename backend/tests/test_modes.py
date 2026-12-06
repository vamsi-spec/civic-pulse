"""Production phase P1: demo tools switched off in production, public summary, master data import."""

import json

import pytest
from django.core.management import CommandError, call_command

from apps.accounts.models import User
from apps.core.models import Category, Department
from apps.geo.models import Ward

pytestmark = pytest.mark.django_db

SQUARE = {"type": "Polygon", "coordinates": [[[83.30, 17.70], [83.31, 17.70], [83.31, 17.71], [83.30, 17.71],
                                              [83.30, 17.70]]]}


@pytest.fixture
def production(settings):
    settings.APP_MODE = "production"
    settings.DEMO_CLOCK = False
    return settings


def test_demo_tools_refuse_in_production(world, login, production):
    res = login(world["admin"]).post("/api/demo/reset/")
    assert res.status_code == 403 and "production" in res.json()["detail"]
    for cmd in ("seed_demo", "load_test"):
        with pytest.raises(CommandError, match="production"):
            call_command(cmd)


def test_meta_reports_mode_and_clock(api, production):
    data = api.get("/api/meta/").json()
    assert data["appMode"] == "production" and data["demoClock"] is False and "serverNow" in data


def test_new_staff_get_a_setup_link_not_a_password_in_production(world, login, production, settings):
    res = login(world["admin"]).post("/api/users/", {"name": "R. Kumar", "email": "r.kumar@gvmc.test",
                                                     "role": "officer", "wards": [1]}, format="json")
    assert res.status_code == 201, res.content
    assert "account/setup?token=" in res.json()["setupLink"] and "temporaryPassword" not in res.json()
    user = User.objects.get(email="r.kumar@gvmc.test")
    assert not user.has_usable_password() and not user.check_password(settings.DEMO_PASSWORD)


def test_demo_mode_keeps_the_shared_password(world, login, settings):
    settings.APP_MODE = "demo"
    res = login(world["admin"]).post("/api/users/", {"name": "D. Demo", "email": "d.demo@gvmc.test",
                                                     "role": "officer"}, format="json")
    assert res.status_code == 201 and "temporaryPassword" not in res.json()
    assert User.objects.get(email="d.demo@gvmc.test").check_password(settings.DEMO_PASSWORD)


def test_public_summary_has_counts_but_no_personal_data(world, api):
    from django.core.cache import cache

    cache.clear()
    data = api.get("/api/public/summary/").json()
    assert data["total"] == sum(w["count"] for w in data["wards"]) and data["days"] == 90
    text = json.dumps(data)
    assert "CP-AP" not in text and world["citizen"].email not in text and "phone" not in text


# ------------------------------------------------------------------ master data
def write_master(tmp_path, staff_rows="", categories=None):
    (tmp_path / "wards.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"number": 7, "zone": "Zone 1", "lgdCode": "1297929"}, "geometry": SQUARE}]}))
    (tmp_path / "ward_names.csv").write_text("ward_no,locality\n7,Rushikonda\n")
    (tmp_path / "departments.csv").write_text("code,name,head\nroads,Roads & Buildings,G. Rao\nparks,Parks,\n")
    (tmp_path / "categories.csv").write_text(categories or (
        "code,name,department,severity,sla_hours,is_safety,color\n"
        "pothole,Pothole,roads,0.6,72,no,#9C755F\nfallen_tree,Fallen Tree,parks,0.9,12,yes,#2E7D32\n"))
    (tmp_path / "staff.csv").write_text("name,email,phone,role,department,wards\n" + staff_rows)
    return tmp_path


def test_master_data_report_changes_nothing(world, tmp_path):
    folder = write_master(tmp_path, "S. Devi,s.devi@gvmc.test,,field,parks,7\n")
    call_command("import_master_data", dir=str(folder))
    assert not Ward.objects.filter(number=7).exists() and not Department.objects.filter(code="parks").exists()


def test_master_data_commit(world, tmp_path):
    folder = write_master(tmp_path, "S. Devi,s.devi@gvmc.test,+91 90000 00002,field,parks,7\n"
                                    "A. Rao,a.rao@gvmc.test,,officer,,7;1\n")
    call_command("import_master_data", dir=str(folder), commit=True, city_population=50000)
    ward = Ward.objects.get(number=7)
    assert ward.name == "Rushikonda" and ward.population_estimated and ward.lgd_code == "1297929"
    assert 1.0 < ward.area_km2 < 1.3  # about 1.06 km × 1.11 km
    assert Category.objects.get(code="fallen_tree").is_safety
    devi = User.objects.get(email="s.devi@gvmc.test")
    assert devi.department_id == "parks" and not devi.has_usable_password() and devi.staff_code.startswith("U")
    assert sorted(User.objects.get(email="a.rao@gvmc.test").wards.values_list("number", flat=True)) == [1, 7]
    call_command("import_master_data", dir=str(folder), commit=True)  # running twice updates, never duplicates
    assert User.objects.filter(email="s.devi@gvmc.test").count() == 1


def test_master_data_rejects_bad_files(world, tmp_path):
    folder = write_master(tmp_path, "X,not-an-email,,field,parks,7\n", categories=(
        "code,name,department,severity,sla_hours\npothole,Pothole,nowhere,2,0\n"))
    with pytest.raises(CommandError, match="problem"):
        call_command("import_master_data", dir=str(folder), commit=True)
    assert not Ward.objects.filter(number=7).exists()  # nothing applied
