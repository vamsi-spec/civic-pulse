from types import SimpleNamespace

import pytest
from rest_framework.test import APIRequestFactory

from apps.accounts.permissions import (
    CanViewComplaint,
    IsAdmin,
    IsAssignedFieldStaff,
    IsCitizen,
    IsCommissioner,
    IsDepartmentReviewer,
    IsFieldStaff,
    IsOfficer,
    IsReviewer,
    IsStaff,
    role_required,
)

pytestmark = pytest.mark.django_db
ROLES = ["citizen", "officer", "field", "reviewer", "commissioner", "admin"]


def request_as(user):
    req = APIRequestFactory().get("/")
    req.user = user
    return req


@pytest.mark.parametrize(
    "perm, allowed",
    [
        (IsCitizen, {"citizen", "admin"}),
        (IsOfficer, {"officer", "admin"}),
        (IsFieldStaff, {"field", "admin"}),
        (IsReviewer, {"reviewer", "admin"}),
        (IsCommissioner, {"commissioner", "admin"}),
        (IsAdmin, {"admin"}),
        (IsStaff, {"officer", "field", "reviewer", "commissioner", "admin"}),
        (role_required("officer", "commissioner"), {"officer", "commissioner", "admin"}),
    ],
)
def test_role_permissions(make_user, perm, allowed):
    for role in ROLES:
        assert perm().has_permission(request_as(make_user(role)), None) == (role in allowed), role


def test_anonymous_is_refused():
    from django.contrib.auth.models import AnonymousUser

    assert not IsStaff().has_permission(request_as(AnonymousUser()), None)


def test_citizen_sees_only_own_complaints(make_user):
    me, other = make_user("citizen"), make_user("citizen")
    mine = SimpleNamespace(citizen_id=me.id, assigned_to_id=None)
    theirs = SimpleNamespace(citizen_id=other.id, assigned_to_id=None)
    perm = CanViewComplaint()
    assert perm.has_object_permission(request_as(me), None, mine)
    assert not perm.has_object_permission(request_as(me), None, theirs)


def test_field_staff_see_only_their_jobs(make_user):
    worker, officer = make_user("field"), make_user("officer")
    job = SimpleNamespace(citizen_id=None, assigned_to_id=worker.id)
    other_job = SimpleNamespace(citizen_id=None, assigned_to_id=999)
    assert CanViewComplaint().has_object_permission(request_as(worker), None, job)
    assert not CanViewComplaint().has_object_permission(request_as(worker), None, other_job)
    assert CanViewComplaint().has_object_permission(request_as(officer), None, other_job)
    assert IsAssignedFieldStaff().has_object_permission(request_as(worker), None, job)
    assert not IsAssignedFieldStaff().has_object_permission(request_as(worker), None, other_job)


def test_reviewer_limited_to_own_department(make_user, reference):
    reviewer = make_user("reviewer", department=reference["drainage"])
    drainage_ev = SimpleNamespace(complaint=SimpleNamespace(department_id="drainage"))
    roads_ev = SimpleNamespace(complaint=SimpleNamespace(department_id="roads"))
    perm = IsDepartmentReviewer()
    assert perm.has_object_permission(request_as(reviewer), None, drainage_ev)
    assert not perm.has_object_permission(request_as(reviewer), None, roads_ev)
    assert perm.has_object_permission(request_as(make_user("admin")), None, roads_ev)
