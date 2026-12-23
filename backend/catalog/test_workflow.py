from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import Client, TestCase
from django.urls import reverse

from .models import Application
from .roles import CURATOR, ROLE_GROUPS, STUDENT


class CuratorWorkflowTests(TestCase):
    fixtures = ["demo_catalog"]

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.curator = User.objects.create_user(username="curator_flow")
        cls.student = User.objects.create_user(username="student_flow")
        cls.curator.groups.add(Group.objects.get(name=ROLE_GROUPS[CURATOR]))
        cls.student.groups.add(Group.objects.get(name=ROLE_GROUPS[STUDENT]))
        cls.row = Application.objects.create(student=cls.student, placement_id=1, motivation="Полевые наблюдения")

    def test_queue_is_private_and_filterable(self):
        queue = reverse("curator-applications")
        self.assertEqual(self.client.get(queue).status_code, 403)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(queue).status_code, 403)
        self.client.force_login(self.curator)
        rows = self.client.get(queue, {"status": "submitted"})
        self.assertEqual(rows.status_code, 200)
        self.assertIn("no-store", rows.headers["Cache-Control"])
        self.assertEqual([(r["id"], r["student_username"]) for r in rows.json()],
                         [(self.row.pk, self.student.username)])
        self.assertEqual(self.client.get(queue, {"status": "approved"}).json(), [])
        self.assertEqual(self.client.get(queue, {"status": "unknown"}).status_code, 400)

    def test_approval_then_completion_is_ordered_and_server_controlled(self):
        approve = reverse("application-approve", args=[self.row.pk])
        complete = reverse("application-complete", args=[self.row.pk])
        client = Client(enforce_csrf_checks=True)

        def post(url, payload):
            token = client.get(reverse("auth-csrf")).json()["csrf_token"]
            return client.post(url, payload, content_type="application/json", headers={"X-CSRFToken": token})

        client.force_login(self.student)
        self.assertEqual(post(approve, {}).status_code, 403)
        client.force_login(self.curator)
        self.assertEqual(client.post(approve, {}, content_type="application/json").status_code, 403)
        self.assertEqual(post(approve, {"status": "completed"}).status_code, 400)
        self.assertEqual(post(complete, {}).status_code, 409)
        self.assertEqual(post(approve, {}).json()["status"], "approved")
        self.assertEqual(post(approve, {}).status_code, 409)
        self.assertEqual(post(complete, {}).json()["status"], "completed")
        self.assertEqual(post(complete, {}).status_code, 409)
        self.row.refresh_from_db()
        self.assertEqual(self.row.status, Application.Status.COMPLETED)
