from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser, Group
from django.test import Client, TestCase
from rest_framework.test import APIRequestFactory, force_authenticate
from rest_framework.response import Response
from rest_framework.views import APIView

from .roles import CURATOR, ROLE_GROUPS, STUDENT, IsCurator, IsStudent


CSRF = "/api/auth/csrf/"
SESSION = "/api/auth/session/"
LOGIN = "/api/auth/login/"
LOGOUT = "/api/auth/logout/"


def allow(role, user):
    """Test the permission at DRF's dispatch boundary, not a production route."""
    class RoleView(APIView):
        permission_classes = [role]

        def get(self, request):
            return Response({"allowed": True})

    request = APIRequestFactory().get("/")
    if not isinstance(user, AnonymousUser):
        force_authenticate(request, user=user)
    return RoleView.as_view()(request).status_code


class SessionAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        # Test fixture only; not a runtime or shared demo password.
        cls.password = "a fictitious test password"
        cls.student = User.objects.create_user(username="student_fixture", password=cls.password)
        cls.curator = User.objects.create_user(username="curator_fixture", password=cls.password)
        cls.staff_unassigned = User.objects.create_user(username="staff_fixture", is_staff=True)
        cls.ambiguous = User.objects.create_user(username="ambiguous_fixture")
        student_group = Group.objects.get(name=ROLE_GROUPS[STUDENT])
        curator_group = Group.objects.get(name=ROLE_GROUPS[CURATOR])
        cls.student.groups.add(student_group)
        cls.curator.groups.add(curator_group)
        cls.ambiguous.groups.add(student_group, curator_group)

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

    def token(self):
        reply = self.client.get(CSRF)
        self.assertIn("no-store", reply.headers["Cache-Control"])
        return reply.json()["csrf_token"]

    def sign_in(self, user, **kwargs):
        return self.client.post(LOGIN, {"username": user.get_username(), "password": self.password},
                                content_type="application/json", **kwargs)

    def test_guest_session_minimal_and_not_cached(self):
        reply = self.client.get(SESSION)
        self.assertEqual(reply.json(), {"authenticated": False, "user": None})
        self.assertIn("no-store", reply.headers["Cache-Control"])

    def test_login_needs_csrf_even_for_guest(self):
        self.assertEqual(self.sign_in(self.student).status_code, 403)
        self.token()  # A cookie alone is not a request CSRF header.
        reply = self.sign_in(self.student)
        self.assertEqual(reply.status_code, 403)
        self.assertIn("detail", reply.json())

    def test_guest_valid_student_login_and_curator_login(self):
        for role, user in [(STUDENT, self.student), (CURATOR, self.curator)]:
            with self.subTest(role=role):
                self.client = Client(enforce_csrf_checks=True)
                reply = self.sign_in(user, headers={"X-CSRFToken": self.token()})
                self.assertEqual(reply.status_code, 200)
                self.assertTrue(reply.cookies["sessionid"]["httponly"])
                self.assertEqual(reply.json(), {"authenticated": True, "user": {
                    "username": user.get_username(), "role": role}})
                self.assertEqual(self.client.get(SESSION).json(), reply.json())

    def test_logout_needs_csrf_and_ends_the_session(self):
        self.assertEqual(self.sign_in(self.student, headers={"X-CSRFToken": self.token()}).status_code, 200)
        self.assertEqual(self.client.post(LOGOUT).status_code, 403)
        self.assertTrue(self.client.get(SESSION).json()["authenticated"])
        self.assertEqual(self.client.post(LOGOUT, headers={"X-CSRFToken": self.token()}).status_code, 200)
        self.assertEqual(self.client.get(SESSION).json(), {"authenticated": False, "user": None})

    def test_valid_csrf_and_incorrect_credentials_do_not_create_session(self):
        reply = self.client.post(LOGIN, {"username": self.student.get_username(), "password": "other"},
                                 content_type="application/json", headers={"X-CSRFToken": self.token()})
        self.assertEqual(reply.status_code, 401)
        self.assertFalse(self.client.get(SESSION).json()["authenticated"])

    def test_session_changes_only_through_post(self):
        self.assertEqual(self.client.get(LOGIN).status_code, 405)
        self.assertEqual(self.client.get(LOGOUT).status_code, 405)

    def test_malformed_request_has_a_clear_status(self):
        headers = {"X-CSRFToken": self.token()}
        reply = self.client.post(LOGIN, "[", content_type="application/json", headers=headers)
        self.assertEqual(reply.status_code, 400)
        reply = self.client.post(LOGIN, "plain", content_type="text/plain", headers=headers)
        self.assertEqual(reply.status_code, 415)

    def test_role_gates_are_exclusive_and_staff_does_not_imply_curator(self):
        self.assertEqual(allow(IsStudent, self.student), 200)
        self.assertEqual(allow(IsCurator, self.curator), 200)
        self.assertEqual(allow(IsCurator, self.student), 403)
        self.assertEqual(allow(IsStudent, self.curator), 403)
        for user in [AnonymousUser(), self.staff_unassigned, self.ambiguous]:
            self.assertEqual(allow(IsStudent, user), 403)
            self.assertEqual(allow(IsCurator, user), 403)
        self.student.is_active = False
        self.assertEqual(allow(IsStudent, self.student), 403)
