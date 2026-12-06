"""
Who may do what. View-level classes check the role; object-level classes check ownership.

    permission_classes = [IsOfficer]                 # one role (admins are always allowed)
    permission_classes = [role_required("officer", "reviewer")]
"""

from rest_framework.permissions import SAFE_METHODS, BasePermission

from .models import User

R = User.Role
STAFF_ROLES = (R.OFFICER, R.FIELD, R.REVIEWER, R.COMMISSIONER, R.ADMIN)


class HasRole(BasePermission):
    roles: tuple = ()
    message = "Your role is not allowed to do this."

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        return user.role == R.ADMIN or user.role in self.roles


def role_required(*roles):
    """Build a permission class for any combination of roles."""
    return type("RoleRequired_" + "_".join(roles), (HasRole,), {"roles": tuple(roles)})


class IsCitizen(HasRole):
    roles = (R.CITIZEN,)


class IsOfficer(HasRole):
    roles = (R.OFFICER,)


class IsFieldStaff(HasRole):
    roles = (R.FIELD,)


class IsReviewer(HasRole):
    roles = (R.REVIEWER,)


class IsCommissioner(HasRole):
    roles = (R.COMMISSIONER,)


class IsAdmin(HasRole):
    roles = ()  # admin only


class IsStaff(HasRole):
    """Any municipal employee (everyone except citizens)."""

    roles = STAFF_ROLES


class ReadOnlyOrAdmin(BasePermission):
    """Anyone signed in may read; only admins may change."""

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        return request.method in SAFE_METHODS or request.user.role == R.ADMIN


# ---------------------------------------------------------------- object rules
class CanViewComplaint(BasePermission):
    """Citizens see only their own complaints; field staff only jobs assigned to them; other staff see all."""

    def has_object_permission(self, request, view, obj):
        user = request.user
        if user.role == R.CITIZEN:
            return obj.citizen_id == user.id
        if user.role == R.FIELD:
            return obj.assigned_to_id == user.id
        return user.role in STAFF_ROLES


class IsAssignedFieldStaff(BasePermission):
    """Only the field worker the job is assigned to may upload evidence for it."""

    def has_object_permission(self, request, view, obj):
        complaint = getattr(obj, "complaint", obj)
        return request.user.role == R.ADMIN or complaint.assigned_to_id == request.user.id


class IsDepartmentReviewer(BasePermission):
    """Reviewers act only on evidence for complaints in their own department."""

    def has_object_permission(self, request, view, obj):
        user = request.user
        if user.role == R.ADMIN:
            return True
        complaint = getattr(obj, "complaint", obj)
        return user.role == R.REVIEWER and user.department_id is not None and (
            complaint.department_id == user.department_id
        )
