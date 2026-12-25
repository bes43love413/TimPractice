from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import sleep
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import IntegrityError, OperationalError, close_old_connections, connection, transaction
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse

from .models import Application, ApplicationStatusEvent, Notification
from .notification_service import notify_application_event
from .roles import CURATOR, ROLE_GROUPS, STUDENT


class NotificationTests(TestCase):
    fixtures = ["demo_catalog"]

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        sg = Group.objects.get(name=ROLE_GROUPS[STUDENT])
        cg = Group.objects.get(name=ROLE_GROUPS[CURATOR])
        cls.student = User.objects.create_user(username="notice_student")
        cls.peer = User.objects.create_user(username="notice_peer")
        cls.curator = User.objects.create_user(username="notice_curator")
        cls.curator2 = User.objects.create_user(username="notice_other_curator")
        cls.dual = User.objects.create_user(username="notice_dual")
        cls.staff = User.objects.create_user(username="notice_staff", is_staff=True)
        cls.inactive = User.objects.create_user(username="notice_inactive", is_active=False)
        cls.student.groups.add(sg)
        cls.peer.groups.add(sg)
        cls.curator.groups.add(cg)
        cls.curator2.groups.add(cg)
        cls.dual.groups.add(sg, cg)
        cls.inactive.groups.add(cg)

    def setUp(self):
        self.student_client = Client(enforce_csrf_checks=True)
        self.student_client.force_login(self.student)
        self.curator_client = Client(enforce_csrf_checks=True)
        self.curator_client.force_login(self.curator)
        self.peer_client = Client(enforce_csrf_checks=True)
        self.peer_client.force_login(self.peer)

    def request(self, client, method, name, payload, *args):
        token = client.get(reverse("auth-csrf")).json()["csrf_token"]
        return getattr(client, method)(
            reverse(name, args=args), payload, content_type="application/json", headers={"X-CSRFToken": token},
        )

    def submit(self):
        row = self.request(self.student_client, "post", "student-applications", {"placement": 1, "motivation": "Work"})
        self.assertEqual(row.status_code, 201, row.content)
        return row.json()["id"]

    def decide(self, pk, action, payload):
        return self.request(self.curator_client, "post", "application-" + action, payload, pk)

    def inbox(self, client, **query):
        response = client.get(reverse("notifications"), query)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertIn("no-store", response.headers["Cache-Control"])
        return response.json()

    def test_submit_fans_out_to_active_curators_without_notifying_applicant(self):
        pk = self.submit()
        self.assertEqual(self.inbox(self.student_client), {"results": [], "count": 0, "unread_count": 0})
        self.assertEqual(list(Notification.objects.order_by("recipient_id").values_list("recipient_id", flat=True)),
                         sorted([self.curator.pk, self.curator2.pk]))
        rows = self.inbox(self.curator_client)
        self.assertEqual((rows["count"], rows["unread_count"]), (1, 1))
        notice = rows["results"][0]
        self.assertEqual((notice["application"], notice["kind"], notice["status"]), (pk, "application_submitted", "submitted"))
        self.assertIn(self.student.username, notice["message"])
        self.assertIsNone(notice["read_at"])
        self.assertFalse(notice["is_read"])
        self.assertEqual(self.inbox(self.peer_client)["results"], [])

    def test_lifecycle_delivers_only_actual_changes_once(self):
        pk = self.submit()
        duplicate = self.request(self.student_client, "post", "student-applications", {"placement": 1, "motivation": "Again"})
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(self.decide(pk, "return", {"reason": ""}).status_code, 400)
        self.assertEqual(self.decide(pk, "return", {"reason": "Clarify"}).status_code, 200)
        self.assertEqual(self.decide(pk, "return", {"reason": "Again"}).status_code, 409)
        first = self.inbox(self.student_client)["results"][0]
        self.assertEqual((first["kind"], first["status"], first["reason"]), ("status_changed", "returned", "Clarify"))
        foreign = self.request(self.peer_client, "post", "application-resubmit", {"motivation": "Foreign"}, pk)
        self.assertEqual(foreign.status_code, 404)
        self.assertEqual(self.request(self.student_client, "post", "application-resubmit", {"motivation": "Work"}, pk).status_code, 400)
        self.assertEqual(self.request(self.student_client, "post", "application-resubmit", {"motivation": "Edited"}, pk).status_code, 200)
        self.assertEqual(self.decide(pk, "approve", {}).status_code, 200)
        self.assertEqual(self.decide(pk, "approve", {}).status_code, 409)
        self.assertEqual(self.decide(pk, "complete", {}).status_code, 200)
        self.assertEqual(self.decide(pk, "complete", {}).status_code, 409)
        own = self.inbox(self.student_client)["results"]
        self.assertEqual([n["status"] for n in own], ["completed", "approved", "submitted", "returned"])
        curator = self.inbox(self.curator_client)["results"]
        self.assertEqual([n["kind"] for n in curator], ["application_resubmitted", "application_submitted"])
        self.assertEqual(Notification.objects.count(), 8)
        self.assertEqual(ApplicationStatusEvent.objects.filter(application_id=pk).count(), 5)

    def test_read_and_unread_are_idempotent_per_recipient(self):
        self.submit()
        notice = Notification.objects.get(recipient=self.curator)
        other = Notification.objects.get(recipient=self.curator2)
        url = reverse("notification-read-state", args=[notice.pk])
        self.assertEqual(self.curator_client.patch(url, {"is_read": True}, content_type="application/json").status_code, 403)
        token = self.curator_client.get(reverse("auth-csrf")).json()["csrf_token"]
        self.assertEqual(self.curator_client.patch(url, {"is_read": "true"}, content_type="application/json",
                                                    headers={"X-CSRFToken": token}).status_code, 400)
        self.assertEqual(self.request(self.curator_client, "patch", "notification-read-state",
                                      {"is_read": True, "recipient": self.student.pk}, notice.pk).status_code, 400)
        before = self.curator_client.get(reverse("notification-unread-count"))
        self.assertEqual(before.json(), {"unread_count": 1})
        one = self.request(self.curator_client, "patch", "notification-read-state", {"is_read": True}, notice.pk)
        self.assertEqual(one.status_code, 200, one.content)
        two = self.request(self.curator_client, "patch", "notification-read-state", {"is_read": True}, notice.pk)
        self.assertEqual(one.json()["read_at"], two.json()["read_at"])
        self.assertTrue(two.json()["is_read"])
        self.assertEqual(self.inbox(self.curator_client, unread="true")["count"], 0)
        self.assertEqual(self.inbox(self.curator_client, unread="false")["count"], 1)
        self.assertEqual(self.curator_client.get(reverse("notification-unread-count")).json(), {"unread_count": 0})
        other.refresh_from_db()
        self.assertIsNone(other.read_at)
        self.assertEqual(self.request(self.curator_client, "patch", "notification-read-state", {"is_read": True}, other.pk).status_code, 404)
        self.assertEqual(self.request(self.peer_client, "patch", "notification-read-state", {"is_read": True}, notice.pk).status_code, 404)
        self.assertEqual(self.request(self.curator_client, "patch", "notification-read-state", {"is_read": False}, notice.pk).json()["read_at"], None)
        self.assertFalse(self.request(self.curator_client, "patch", "notification-read-state", {"is_read": False}, notice.pk).json()["is_read"])
        self.assertEqual(self.curator_client.get(reverse("notification-unread-count")).json(), {"unread_count": 1})

    def test_auth_permissions_and_role_changes(self):
        pk = self.submit()
        self.decide(pk, "return", {"reason": "Clarify"})
        notice = Notification.objects.get(recipient=self.student)
        for user in [None, self.dual, self.staff, self.inactive]:
            client = Client()
            if user:
                client.force_login(user)
            self.assertEqual(client.get(reverse("notifications")).status_code, 403)
            self.assertEqual(client.get(reverse("notification-unread-count")).status_code, 403)
            self.assertEqual(client.patch(reverse("notification-read-state", args=[notice.pk]), {"is_read": True},
                                          content_type="application/json").status_code, 403)
        curators = Group.objects.get(name=ROLE_GROUPS[CURATOR])
        self.student.groups.clear()
        self.student.groups.add(curators)
        self.assertEqual(self.inbox(self.student_client)["results"], [])
        self.assertEqual(self.request(self.student_client, "patch", "notification-read-state", {"is_read": True}, notice.pk).status_code, 404)

    def test_service_retry_and_unique_database_constraint(self):
        pk = self.submit()
        event = ApplicationStatusEvent.objects.get(application_id=pk)
        twice = Notification.objects.get(recipient=self.curator)
        self.request(self.curator_client, "patch", "notification-read-state", {"is_read": True}, twice.pk)
        twice.refresh_from_db()
        first_read = twice.read_at
        notify_application_event(event)
        notify_application_event(event)
        self.assertEqual(Notification.objects.count(), 2)
        twice.refresh_from_db()
        self.assertEqual(first_read, twice.read_at)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Notification.objects.create(event=event, recipient=self.curator, kind=Notification.Kind.APPLICATION_SUBMITTED)

    def test_failed_notification_creation_rolls_back_status_history_and_inbox(self):
        pk = self.submit()
        self.curator_client.raise_request_exception = False
        with patch("catalog.notification_service.Notification.objects.get_or_create", side_effect=RuntimeError("test")):
            response = self.decide(pk, "return", {"reason": "Clarify"})
        self.assertEqual(response.status_code, 500)
        self.assertEqual(Application.objects.get(pk=pk).status, "submitted")
        self.assertEqual(ApplicationStatusEvent.objects.filter(application_id=pk).count(), 1)
        self.assertEqual(Notification.objects.count(), 2)

    def test_failed_submission_notification_rolls_back_new_application(self):
        self.student_client.raise_request_exception = False
        original = Notification.objects.get_or_create
        calls = 0

        def fail_second(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError("test")
            return original(*args, **kwargs)

        with patch("catalog.notification_service.Notification.objects.get_or_create", side_effect=fail_second):
            response = self.request(self.student_client, "post", "student-applications", {"placement": 1, "motivation": "Work"})
        self.assertEqual(response.status_code, 500)
        self.assertFalse(Application.objects.exists())
        self.assertFalse(ApplicationStatusEvent.objects.exists())
        self.assertFalse(Notification.objects.exists())

    def test_list_filters_and_pagination_are_scoped_and_validated(self):
        one = self.submit()
        self.decide(one, "return", {"reason": "Clarify"})
        self.request(self.student_client, "post", "application-resubmit", {"motivation": "Updated"}, one)
        self.assertEqual(self.inbox(self.curator_client, limit=1, offset=0)["results"][0]["kind"], "application_resubmitted")
        second = self.inbox(self.curator_client, limit=1, offset=1)
        self.assertEqual((second["count"], second["results"][0]["kind"]), (2, "application_submitted"))
        for query in [{"limit": 0}, {"limit": 101}, {"offset": -1}, {"unread": "bad"}, {"recipient": self.student.pk}]:
            self.assertEqual(self.curator_client.get(reverse("notifications"), query).status_code, 400)


class ConcurrentNotificationTests(TransactionTestCase):
    fixtures = ["demo_catalog"]

    def test_concurrent_retries_create_one_notification_for_each_recipient(self):
        User = get_user_model()
        student = User.objects.create_user(username="notify_race_student")
        stu_group, cur_group = [Group.objects.get_or_create(name=ROLE_GROUPS[role])[0] for role in (STUDENT, CURATOR)]
        student.groups.add(stu_group)
        curator = User.objects.create_user(username="notify_race_curator")
        curator.groups.add(cur_group)
        client = Client()
        client.force_login(student)
        pk = client.post(reverse("student-applications"), {"placement": 1, "motivation": "Work"},
                         content_type="application/json").json()["id"]
        event_id = ApplicationStatusEvent.objects.get(application_id=pk).pk
        Notification.objects.all().delete()
        barrier = Barrier(2)

        def worker():
            close_old_connections()
            try:
                barrier.wait(timeout=5)
                for attempt in range(20):
                    try:
                        event = ApplicationStatusEvent.objects.get(pk=event_id)
                        notify_application_event(event)
                        return
                    except OperationalError as error:
                        # Django's shared-memory SQLite test database may reject a concurrent
                        # writer immediately. Retry the whole transaction, not individual rows.
                        if connection.vendor != "sqlite" or "locked" not in str(error).lower() or attempt == 19:
                            raise
                        sleep(0.01 * (attempt + 1))
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(worker) for _ in range(2)]
            for future in futures:
                future.result(timeout=10)
        self.assertEqual(Notification.objects.filter(event_id=event_id, recipient=curator).count(), 1)
        self.assertEqual(Notification.objects.count(), 1)
