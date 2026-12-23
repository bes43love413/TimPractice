from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import Client, TestCase
from django.urls import reverse

from .models import Application
from .roles import CURATOR, ROLE_GROUPS, STUDENT


class ApplicationReturnTests(TestCase):
    fixtures = ["demo_catalog"]

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        student_group = Group.objects.get(name=ROLE_GROUPS[STUDENT])
        curator_group = Group.objects.get(name=ROLE_GROUPS[CURATOR])
        cls.student = User.objects.create_user(username="return_student")
        cls.peer = User.objects.create_user(username="return_peer")
        cls.curator = User.objects.create_user(username="return_curator")
        cls.student.groups.add(student_group)
        cls.peer.groups.add(student_group)
        cls.curator.groups.add(curator_group)

    def setUp(self):
        self.student_client = Client(enforce_csrf_checks=True)
        self.student_client.force_login(self.student)
        self.curator_client = Client(enforce_csrf_checks=True)
        self.curator_client.force_login(self.curator)
        self.peer_client = Client(enforce_csrf_checks=True)
        self.peer_client.force_login(self.peer)

        self.applications_url = reverse("student-applications")
        self.original_motivation = "Хочу анализировать агроданные"
        self.corrected_motivation = "Хочу проверять табличные данные и строить отчёты"
        self.reason = "Уточните интересующие задачи"
        response = self.post(
            self.student_client,
            self.applications_url,
            {"placement": 2, "motivation": self.original_motivation},
        )
        self.assertEqual(response.status_code, 201)
        self.application_id = response.json()["id"]
        self.return_url = reverse("application-return", args=[self.application_id])
        self.resubmit_url = reverse("application-resubmit", args=[self.application_id])

    def post(self, client, url, payload):
        csrf = client.get(reverse("auth-csrf")).json()["csrf_token"]
        return client.post(url, payload, content_type="application/json",
                           headers={"X-CSRFToken": csrf})

    def return_application(self):
        response = self.post(self.curator_client, self.return_url, {"reason": self.reason})
        self.assertEqual(response.status_code, 200)
        return response

    def test_return_without_reason_preserves_submitted_application(self):
        for reason in ("", " \t"):
            with self.subTest(reason=reason):
                response = self.post(self.curator_client, self.return_url, {"reason": reason})
                self.assertEqual(response.status_code, 400)
                application = Application.objects.get(pk=self.application_id)
                self.assertEqual(application.status, Application.Status.SUBMITTED)
                self.assertEqual(application.return_reason, "")
                self.assertEqual(application.motivation, self.original_motivation)

    def test_return_with_reason_changes_status_to_returned(self):
        response = self.return_application()
        self.assertEqual(response.json()["id"], self.application_id)
        self.assertEqual(response.json()["status"], Application.Status.RETURNED)
        self.assertEqual(response.json()["return_reason"], self.reason)
        application = Application.objects.get(pk=self.application_id)
        self.assertEqual(application.status, Application.Status.RETURNED)
        self.assertEqual(application.return_reason, self.reason)

    def test_owner_sees_return_reason_in_application_list(self):
        self.return_application()
        response = self.student_client.get(self.applications_url)
        self.assertEqual(response.status_code, 200)
        rows = response.json()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["id"], self.application_id)
        self.assertEqual(rows[0]["status"], Application.Status.RETURNED)
        self.assertEqual(rows[0]["return_reason"], self.reason)

    def test_owner_resubmits_updated_motivation_without_duplicate(self):
        self.return_application()
        count_before = Application.objects.count()
        response = self.post(self.student_client, self.resubmit_url,
                             {"motivation": self.corrected_motivation})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["id"], self.application_id)
        self.assertEqual(data["status"], Application.Status.SUBMITTED)
        self.assertEqual(data["motivation"], self.corrected_motivation)
        self.assertEqual(data["return_reason"], "")

        application = Application.objects.get(pk=self.application_id)
        self.assertEqual(application.student, self.student)
        self.assertEqual(application.placement_id, 2)
        self.assertEqual(application.status, Application.Status.SUBMITTED)
        self.assertEqual(application.motivation, self.corrected_motivation)
        self.assertEqual(application.return_reason, "")
        self.assertEqual(Application.objects.count(), count_before)
        self.assertEqual(Application.objects.filter(student=self.student, placement_id=2).count(), 1)
        listing = self.student_client.get(self.applications_url)
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.json(), [data])

    def test_other_student_cannot_resubmit_returned_application(self):
        self.return_application()
        count_before = Application.objects.count()
        response = self.post(self.peer_client, self.resubmit_url,
                             {"motivation": self.corrected_motivation})
        self.assertEqual(response.status_code, 404)
        application = Application.objects.get(pk=self.application_id)
        self.assertEqual(application.student, self.student)
        self.assertEqual(application.status, Application.Status.RETURNED)
        self.assertEqual(application.return_reason, self.reason)
        self.assertEqual(application.motivation, self.original_motivation)
        self.assertEqual(Application.objects.count(), count_before)
