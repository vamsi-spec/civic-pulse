"""B7.3–7.4: CSV import, staff accounts, category settings, dataset export and demo reset."""

import pytest

from apps.accounts.models import User
from apps.complaints.models import Complaint
from apps.core.models import AuditLog, Category
from apps.ingestion.models import ImportBatch

pytestmark = pytest.mark.django_db

CSV = """complaint_id,category,description,latitude,longitude,reported_at,source
EXT-1,Pothole,Big pothole near the bus stop,17.75,83.25,2026-10-02 09:30,Call Centre
EXT-2,manhole,Manhole cover missing on main road,17.76,83.35,2026-10-02 10:00,Web Portal
EXT-3,Pothole,Second pothole further down,17.74,83.26,2026-10-03,
EXT-4,Spaceship,Unknown thing,17.75,83.25,2026-10-02 09:30,
EXT-5,Pothole,,17.75,83.25,2026-10-02 09:30,
EXT-6,Pothole,Somewhere far away,12.9,77.6,2026-10-02 09:30,
EXT-7,Pothole,Bad date,17.75,83.25,02/10/2026,
EXT-1,Pothole,Repeated ID,17.75,83.25,2026-10-02 09:30,
"""


def upload(client, text=CSV, name="calls.csv"):
    return client.post("/api/imports/", {"csv": text, "file_name": name}, format="json")


def test_import_validates_then_commits(world, login):
    admin = login(world["admin"])
    res = upload(admin)
    assert res.status_code == 201, res.content
    batch, rows = res.json()["batch"], res.json()["report"]["rows"]
    assert (batch["rows"], batch["valid"]) == (8, 3)
    assert [r["ok"] for r in rows] == [True, True, True, False, False, False, False, False]
    assert rows[1]["ward"]["number"] == 2 and rows[1]["categoryId"] == "open_manhole"
    assert Complaint.objects.count() == 3  # nothing is created before the admin commits

    res = admin.post(f"/api/imports/{batch['id']}/commit/")
    assert res.status_code == 200, res.content
    created = res.json()["created"]
    assert len(created) == 3
    manhole = Complaint.objects.get(code=created[1])
    assert manhole.is_safety and manhole.ward_id == 2 and not manhole.is_synthetic
    assert manhole.history.first().status == "Submitted"
    assert ImportBatch.objects.get(code=batch["id"]).committed_at is not None
    assert admin.post(f"/api/imports/{batch['id']}/commit/").status_code == 400  # only once
    assert set(AuditLog.objects.values_list("action", flat=True)) >= {"CSV validated", "CSV imported"}
    # the same file again: every ID is now known
    assert upload(admin).json()["batch"]["valid"] == 0


def test_import_rejects_missing_columns_and_non_admins(world, login):
    admin = login(world["admin"])
    res = upload(admin, "id,text\n1,hello\n")
    batch = res.json()["batch"]
    assert res.json()["report"]["missingCols"]
    assert admin.post(f"/api/imports/{batch['id']}/commit/").status_code == 400
    assert upload(login(world["officer"])).status_code == 403
    assert admin.get("/api/imports/").status_code == 200


def test_admin_creates_and_updates_staff(world, login, settings):
    admin = login(world["admin"])
    res = admin.post("/api/users/", {"name": "P. Sravani", "email": "sravani@gvmc.test", "phone": "+91 90000 00001",
                                     "role": "field", "department": "roads", "wards": [1]}, format="json")
    assert res.status_code == 201, res.content
    code = res.json()["id"]
    user = User.objects.get(staff_code=code)
    assert user.check_password(settings.DEMO_PASSWORD) and user.department_id == "roads"
    assert admin.post("/api/users/", {"name": "Again", "email": "sravani@gvmc.test", "role": "field"},
                      format="json").status_code == 400
    assert admin.post("/api/users/", {"name": "Citizen", "email": "c@x.in", "role": "citizen"},
                      format="json").status_code == 400

    res = admin.patch(f"/api/users/{code}/", {"active": False, "role": "reviewer"}, format="json")
    assert res.status_code == 200, res.content
    user.refresh_from_db()
    assert not user.is_active and user.role == "reviewer"
    assert AuditLog.objects.filter(action="User updated").exists()

    me = world["admin"]
    me.staff_code = "U900"
    me.save()
    assert admin.patch("/api/users/U900/", {"active": False}, format="json").status_code == 400
    assert login(world["officer"]).post("/api/users/", {"name": "X", "email": "x@x.in", "role": "field"},
                                        format="json").status_code == 403


def test_admin_saves_categories(world, login):
    admin = login(world["admin"])
    res = admin.put("/api/categories/", [{"id": "pothole", "severity": 0.9, "slaHours": 48}], format="json")
    assert res.status_code == 200, res.content
    pothole = Category.objects.get(code="pothole")
    assert (pothole.severity, pothole.sla_hours) == (0.9, 48)
    assert AuditLog.objects.filter(action="Categories changed").exists()
    assert admin.put("/api/categories/", [{"id": "pothole", "severity": 3}], format="json").status_code == 400
    assert admin.put("/api/categories/", [{"id": "nope"}], format="json").status_code == 400
    assert login(world["officer"]).put("/api/categories/", [], format="json").status_code == 403


def test_dataset_export_from_database(world, login, api):
    res = login(world["admin"]).post("/api/dataset/export/")
    assert res.status_code == 200, res.content
    files = {f["file"]: f for f in res.json()["files"]}
    assert files["complaints.csv"]["rows"] == 3 and "data_dictionary.csv" in files
    assert res.json()["quality"]["uniqueIds"] and res.json()["quality"]["liveRecords"] == 3
    assert res.json()["baseUrl"].endswith("/media/dataset/")
    api.credentials()
    assert api.get("/api/dataset/manifest/").status_code == 200
    assert api.get("/api/dataset/dictionary/").json()[0]["file"] == "complaints.csv"
    assert api.post("/api/dataset/export/").status_code == 401


def test_demo_reset_is_admin_only(world, login):
    assert login(world["officer"]).post("/api/demo/reset/").status_code == 403
