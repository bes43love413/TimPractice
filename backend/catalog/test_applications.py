from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse

from .models import Application
from .roles import CURATOR, ROLE_GROUPS, STUDENT


class StudentApplicationTests(TestCase):
    fixtures = ["demo_catalog"]

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        student_group = Group.objects.get(name=ROLE_GROUPS[STUDENT])
        curator_group = Group.objects.get(name=ROLE_GROUPS[CURATOR])
        cls.student = User.objects.create_user(username="app_student")
        cls.peer = User.objects.create_user(username="app_peer")
        cls.curator = User.objects.create_user(username="app_curator")
        cls.dual = User.objects.create_user(username="app_dual")
        cls.student.groups.add(student_group)
        cls.peer.groups.add(student_group)
        cls.curator.groups.add(curator_group)
        cls.dual.groups.add(student_group, curator_group)

    def setUp(self):
        self.url = reverse("student-applications")
        self.payload = {"placement": 2, "motivation": "Хочу анализировать агроданные"}
        self.client = Client(enforce_csrf_checks=True)

    def submit(self, payload):
        csrf = self.client.get(reverse("auth-csrf")).json()["csrf_token"]
        return self.client.post(self.url, payload, content_type="application/json", headers={"X-CSRFToken": csrf})

    def test_submit_with_csrf_then_list(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(self.url).json(), [])
        self.assertEqual(self.client.post(self.url, self.payload, content_type="application/json").status_code, 403)
        self.assertFalse(Application.objects.exists())
        response = self.submit(self.payload)
        self.assertEqual(response.status_code, 201)
        record = Application.objects.get()
        self.assertEqual((record.student, record.placement_id, record.status, record.motivation),
                         (self.student, 2, "submitted", self.payload["motivation"]))
        self.assertEqual(response.json()["id"], record.pk)
        listing = self.client.get(self.url)
        self.assertEqual(listing.json(), [response.json()])
        self.assertIn("no-store", listing.headers["Cache-Control"])

    def test_guest_curator_and_ambiguous_role_cannot_use_either_method(self):
        for user in [None, self.curator, self.dual]:
            with self.subTest(user=user):
                if user:
                    self.client.force_login(user)
                self.assertEqual(self.client.get(self.url).status_code, 403)
                self.assertEqual(self.submit(self.payload).status_code, 403)
        self.assertFalse(Application.objects.exists())

    def test_duplicate_does_not_change_original(self):
        self.client.force_login(self.student)
        self.assertEqual(self.submit(self.payload).status_code, 201)
        self.assertEqual(self.submit({**self.payload, "motivation": "Другая цель"}).status_code, 409)
        self.assertEqual(Application.objects.get().motivation, self.payload["motivation"])
        with self.assertRaises(IntegrityError), transaction.atomic():
            Application.objects.create(student=self.student, placement_id=2, motivation="Повтор")

    def test_peer_can_apply_to_same_place_but_cannot_see_other_applications(self):
        self.client.force_login(self.student)
        first = self.submit(self.payload).json()
        self.client.force_login(self.peer)
        self.assertEqual(self.client.get(self.url).json(), [])
        second = self.submit(self.payload)
        self.assertEqual(second.status_code, 201)
        self.assertNotEqual(first["id"], second.json()["id"])
        self.assertEqual(self.client.get(self.url).json(), [second.json()])

    def test_fields_and_server_assigned_attributes(self):
        self.client.force_login(self.student)
        for payload in [
            {}, [], {"placement": 2}, {"motivation": "Практика"}, {**self.payload, "placement": 999999},
            {**self.payload, "placement": True}, {**self.payload, "placement": 2**64},
            {**self.payload, "motivation": " \t"}, {**self.payload, "motivation": "а" * 1001},
            {**self.payload, "motivation": 12}, {**self.payload, "student": self.peer.pk},
            {**self.payload, "status": "approved"},
        ]:
            with self.subTest(payload=payload):
                self.assertEqual(self.submit(payload).status_code, 400)
        self.assertFalse(Application.objects.exists())
