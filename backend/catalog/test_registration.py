from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from .roles import STUDENT, ROLE_GROUPS

REGISTER = "/api/auth/register/"
PASSWORD = "Fictitious!Register928$"


class StudentRegistrationTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

    def send(self, **values):
        csrf = self.client.get("/api/auth/csrf/").json()["csrf_token"]
        return self.client.post(REGISTER, values, content_type="application/json",
                                headers={"X-CSRFToken": csrf})

    def test_registration_creates_student_session_without_staff_permissions(self):
        response = self.send(username="new_practitioner", password=PASSWORD)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json(), {"authenticated": True, "user": {
            "username": "new_practitioner", "role": STUDENT}})
        user = get_user_model().objects.get(username="new_practitioner")
        self.assertTrue(user.check_password(PASSWORD))
        self.assertFalse(user.is_staff or user.is_superuser)
        self.assertEqual(list(user.groups.values_list("name", flat=True)), [ROLE_GROUPS[STUDENT]])
        self.assertEqual(self.client.get("/api/applications/").json(), [])
        self.assertEqual(self.client.get("/api/curator/applications/").status_code, 403)

    def test_duplicate_preserves_first_account(self):
        User = get_user_model()
        original = User.objects.create_user(username="occupied", password="old")
        response = self.send(username="OCCUPIED", password=PASSWORD)
        self.assertEqual(response.status_code, 409)
        self.assertTrue(User.objects.get(pk=original.pk).check_password("old"))

    def test_role_injection_is_rejected(self):
        response = self.send(username="not_curator", password=PASSWORD, role="curator")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(get_user_model().objects.filter(username="not_curator").exists())

    def test_weak_password_missing_fields_and_reserved_names(self):
        for values in (
            {"username": "new_practitioner", "password": "12345678"},
            {"username": "new_practitioner"},
            {"username": "demo_new", "password": PASSWORD},
            {"username": "a b", "password": PASSWORD},
        ):
            with self.subTest(values=values):
                self.assertEqual(self.send(**values).status_code, 400)

    def test_csrf_and_method_required(self):
        self.assertEqual(self.client.get(REGISTER).status_code, 405)
        self.assertEqual(self.client.post(REGISTER, {"username": "new_practitioner", "password": PASSWORD},
                                          content_type="application/json").status_code, 403)

    def test_signed_in_account_cannot_register_another(self):
        self.assertEqual(self.send(username="first_student", password=PASSWORD).status_code, 201)
        self.assertEqual(self.send(username="second_student", password=PASSWORD).status_code, 409)
        self.assertFalse(get_user_model().objects.filter(username="second_student").exists())
