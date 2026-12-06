import pytest

pytestmark = pytest.mark.django_db


def test_classify_endpoint(world, login, settings, tmp_path):
    settings.ML_MODELS_DIR = tmp_path
    api = login(world["citizen"])
    res = api.post("/api/ml/classify/", {"text": "manhole moota ledu near the school"}, format="json")
    assert res.status_code == 200
    body = res.json()
    assert body["suggestions"][0]["category"] == "open_manhole" and body["suggestions"][0]["name"] == "Open Manhole"
    assert api.post("/api/ml/classify/", {"text": "hi"}, format="json").status_code == 400


def test_sla_risk_needs_a_trained_model(world, login):
    api = login(world["officer"])
    assert api.get("/api/complaints/CP-AP-00002/sla-risk/").status_code == 503
    assert api.get("/api/complaints/CP-AP-99999/sla-risk/").status_code == 404
    assert login(world["citizen"]).get("/api/complaints/CP-AP-00002/sla-risk/").status_code == 403
