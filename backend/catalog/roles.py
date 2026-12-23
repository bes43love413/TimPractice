"""Domain roles, deliberately independent of Django admin access."""
from rest_framework.permissions import BasePermission

STUDENT = "student"
CURATOR = "curator"
ROLE_GROUPS = {STUDENT: "timpractice_student", CURATOR: "timpractice_curator"}


def domain_role(user):
    if not user.is_authenticated or not user.is_active:
        return None
    memberships = set(user.groups.filter(name__in=ROLE_GROUPS.values()).values_list("name", flat=True))
    # Refuse to grant either role to an account configured with both.
    if len(memberships) != 1:
        return None
    return next(role for role, name in ROLE_GROUPS.items() if name in memberships)


class IsStudent(BasePermission):
    def has_permission(self, request, view):
        return domain_role(request.user) == STUDENT


class IsCurator(BasePermission):
    def has_permission(self, request, view):
        return domain_role(request.user) == CURATOR
