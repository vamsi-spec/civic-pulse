from datetime import timedelta

import pytest
from django.utils import timezone

from apps.complaints.models import Complaint, StatusEvent
from apps.core.models import Category, Department
from apps.geo.models import Ward


@pytest.fixture
def basics(db):
    dept = Department.objects.create(code="drainage", name="Drainage")
    cat = Category.objects.create(code="open_manhole", name="Open Manhole", department=dept, severity=1,
                                  sla_hours=6, is_safety=True)
    ward = Ward.objects.create(number=12, name="Seethammadhara", population=60000)
    return dept, cat, ward


def make_complaint(dept, cat, ward, **extra):
    now = timezone.now()
    data = dict(code="CP-AP-99999", category=cat, department=dept, description="Manhole lid missing", lat=17.74,
                lng=83.31, ward=ward, citizen_name="Test Citizen", created_at=now,
                due_at=now + timedelta(hours=cat.sla_hours))
    data.update(extra)
    return Complaint.objects.create(**data)


def test_complaint_is_open_follows_status(basics):
    c = make_complaint(*basics)
    assert c.is_open
    c.status = Complaint.Status.CLOSED
    assert not c.is_open


def test_history_is_ordered_by_time(basics):
    c = make_complaint(*basics)
    t = c.created_at
    StatusEvent.objects.create(complaint=c, status="Assigned", at=t + timedelta(hours=1), by_name="Officer")
    StatusEvent.objects.create(complaint=c, status="Submitted", at=t, by_name="Citizen")
    assert [e.status for e in c.history.all()] == ["Submitted", "Assigned"]


def test_category_is_protected_while_complaints_exist(basics):
    from django.db.models import ProtectedError

    dept, cat, ward = basics
    make_complaint(dept, cat, ward)
    with pytest.raises(ProtectedError):
        cat.delete()
