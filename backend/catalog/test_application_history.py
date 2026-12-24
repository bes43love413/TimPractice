from datetime import datetime, timezone as utc
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse

from .models import Application, ApplicationStatusEvent
from .roles import CURATOR, ROLE_GROUPS, STUDENT


class ApplicationHistoryTests(TestCase):
    fixtures = ["demo_catalog"]

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.student = User.objects.create_user(username="history-student")
        cls.peer = User.objects.create_user(username="history-peer")
        cls.curator = User.objects.create_user(username="history-curator")
        for user, role in [(cls.student, STUDENT), (cls.peer, STUDENT), (cls.curator, CURATOR)]:
            user.groups.add(Group.objects.get(name=ROLE_GROUPS[role]))

    def setUp(self):
        self.student_client, self.peer_client, self.curator_client = Client(), Client(), Client()
        for client, user in [(self.student_client, self.student), (self.peer_client, self.peer),
                             (self.curator_client, self.curator)]:
            client.force_login(user)

    def post(self, client, route, data, *args):
        return client.post(reverse(route, args=args), data, content_type="application/json")

    def submit(self, motivation="Original motivation"):
        return self.post(self.student_client, "student-applications", {"placement":2,"motivation":motivation})

    def test_complete_real_timeline_and_preserved_motivation(self):
        initial = self.submit()
        self.assertEqual(initial.status_code, 201)
        first = initial.json()
        app_id = first["id"]
        self.assertEqual(first["history"][0]["occurred_at"], first["created_at"])
        self.assertEqual(first["history"][0]["previous_status"], "")
        self.assertTrue(first["history_complete"])
        self.assertEqual(self.submit("Different motivation").status_code,409)
        self.assertEqual(ApplicationStatusEvent.objects.count(),1)
        returned = self.post(self.curator_client,"application-return",
            {"reason":"Add details","expected_event_id":first["history"][-1]["id"]},app_id).json()
        self.assertEqual(returned["return_reason"],"Add details")
        self.assertEqual(self.post(self.student_client,"application-resubmit",{"motivation":"Original motivation"},app_id).status_code,400)
        self.assertEqual(self.post(self.peer_client,"application-resubmit",{"motivation":"Steal data"},app_id).status_code,404)
        self.assertEqual(self.student_client.get(reverse("student-applications")).json(),[returned])
        self.assertEqual(self.peer_client.get(reverse("student-applications")).json(),[])
        revised = self.post(self.student_client,"application-resubmit",
            {"motivation":"Revised motivation","expected_event_id":returned["history"][-1]["id"]},app_id).json()
        self.assertEqual(revised["return_reason"],"")
        self.assertEqual(revised["id"],app_id)
        self.assertEqual(revised["history"][-1]["previous_motivation"],"Original motivation")
        self.assertEqual(revised["history"][-1]["previous_return_reason"],"Add details")
        # A decision made on the original submission cannot accidentally approve a revised submission.
        self.assertEqual(self.post(self.curator_client,"application-approve",
            {"expected_event_id":first["history"][-1]["id"]},app_id).status_code,409)
        approved = self.post(self.curator_client,"application-approve",
            {"expected_event_id":revised["history"][-1]["id"],"comment":"Approved for field work"},app_id).json()
        self.assertEqual(self.post(self.curator_client,"application-return",{"reason":"Too late"},app_id).status_code,409)
        final = self.post(self.curator_client,"application-complete",
            {"expected_event_id":approved["history"][-1]["id"],"comment":"Report accepted"},app_id).json()
        self.assertEqual(final["status"],"completed")
        self.assertEqual(final["id"],app_id)
        self.assertEqual(final["motivation"],"Revised motivation")
        self.assertEqual(final["history"][-1]["comment"],"Report accepted")
        self.assertEqual(final["history"][-2]["comment"],"Approved for field work")
        self.assertEqual([(i["previous_status"],i["new_status"]) for i in final["history"]],
                         [("","submitted"),("submitted","returned"),("returned","submitted"),
                          ("submitted","approved"),("approved","completed")])
        self.assertNotIn("actor",final["history"][0])
        events = ApplicationStatusEvent.objects.filter(application_id=app_id)
        self.assertEqual(list(events.values_list("actor_id",flat=True)),
                         [self.student.pk,self.curator.pk,self.student.pk,self.curator.pk,self.curator.pk])
        self.assertEqual(Application.objects.count(),1)
        self.assertEqual(self.post(self.curator_client,"application-complete",{},app_id).status_code,409)
        self.assertEqual(events.count(),5)

    def test_failures_do_not_write_or_partially_commit_history(self):
        with patch("catalog.application_views.record_application_event",side_effect=RuntimeError("test rollback")):
            with self.assertRaises(RuntimeError):
                self.submit()
        self.assertFalse(Application.objects.exists())
        self.assertFalse(ApplicationStatusEvent.objects.exists())
        row = self.submit().json()
        with patch("catalog.application_history.record_application_event",side_effect=RuntimeError("test rollback")):
            with self.assertRaises(RuntimeError):
                self.post(self.curator_client,"application-return",{"reason":"Fix it"},row["id"])
        self.assertEqual(Application.objects.get(pk=row["id"]).status,"submitted")
        self.assertEqual(ApplicationStatusEvent.objects.count(),1)
        for payload in ({"reason":" "},{"reason":False},{"reason":"Fine","expected_event_id":True},
                        {"reason":"Fine","actor":self.student.pk},{"reason":"Fine","expected_event_id":"1"}):
            self.assertEqual(self.post(self.curator_client,"application-return",payload,row["id"]).status_code,400)
        self.assertEqual(self.post(self.student_client,"application-approve",{},row["id"]).status_code,403)
        self.assertEqual(self.post(self.curator_client,"application-complete",{},row["id"]).status_code,409)
        self.assertEqual(ApplicationStatusEvent.objects.count(),1)

    def test_legacy_rows_are_not_fabricated_and_old_reason_preserved(self):
        row = Application.objects.create(student=self.student,placement_id=1,status="returned",
            return_reason="Existing reason before history",motivation="Existing motivation")
        listing = self.student_client.get(reverse("student-applications")).json()
        self.assertEqual(listing[0]["history"],[])
        self.assertFalse(listing[0]["history_complete"])
        result = self.post(self.student_client,"application-resubmit",
            {"motivation":"Actual revised data","expected_event_id":None},row.pk)
        self.assertEqual(result.status_code,200)
        actual = result.json()
        self.assertFalse(actual["history_complete"])
        self.assertEqual(len(actual["history"]),1)
        event = actual["history"][0]
        self.assertEqual(event["previous_status"],"returned")
        self.assertEqual(event["previous_return_reason"],"Existing reason before history")
        self.assertEqual(event["previous_motivation"],"Existing motivation")
        self.assertEqual(event["new_status"],"submitted")
        self.assertEqual(actual["return_reason"],"")

    def test_database_guards_initial_and_valid_transition(self):
        app = self.submit().json()
        event = ApplicationStatusEvent.objects.get(application_id=app["id"])
        with self.assertRaises(IntegrityError),transaction.atomic():
            ApplicationStatusEvent.objects.create(application=event.application,previous_status="",
                                                   new_status="submitted",motivation="duplicate")
        with self.assertRaises(IntegrityError),transaction.atomic():
            ApplicationStatusEvent.objects.create(application=event.application,previous_status="completed",
                                                   new_status="returned",motivation="invalid")
        self.assertEqual(ApplicationStatusEvent.objects.count(),1)

    def test_curator_date_bounds_sort_and_status_independent_counts(self):
        rows = [Application.objects.create(student=self.student,placement_id=1,motivation="Old"),
                Application.objects.create(student=self.student,placement_id=2,motivation="Newer today"),
                Application.objects.create(student=self.peer,placement_id=2,motivation="New today",status="approved"),
                Application.objects.create(student=self.peer,placement_id=3,motivation="Tomorrow")]
        # In Europe/Moscow 21:00 UTC is midnight of the following date.
        times=[datetime(2026,1,1,20,59,tzinfo=utc.utc),datetime(2026,1,1,21,0,tzinfo=utc.utc),
               datetime(2026,1,2,20,59,tzinfo=utc.utc),datetime(2026,1,2,21,0,tzinfo=utc.utc)]
        for row, moment in zip(rows,times):
            Application.objects.filter(pk=row.pk).update(created_at=moment)
        endpoint=reverse("curator-applications")
        params={"date_from":"2026-01-02","date_to":"2026-01-02","sort":"newest","include_summary":"1"}
        response=self.curator_client.get(endpoint,params)
        self.assertEqual(response.status_code,200)
        payload=response.json()
        self.assertEqual([x["id"] for x in payload["results"]],[rows[2].id,rows[1].id])
        self.assertEqual(payload["total"],2)
        self.assertEqual(payload["pending_count"],1)
        self.assertEqual(payload["counts"],{"submitted":1,"returned":0,"approved":1,"completed":0})
        filtered=self.curator_client.get(endpoint,{**params,"status":"submitted"}).json()
        self.assertEqual([x["id"] for x in filtered["results"]],[rows[1].id])
        self.assertEqual(filtered["counts"],payload["counts"])
        legacy=self.curator_client.get(endpoint,{"sort":"oldest"}).json()
        self.assertEqual([x["id"] for x in legacy],[r.id for r in rows])
        for bad in ({"date_from":"2026-2-1"},{"date_to":"2026-02-31"},{"date_from":"2026-02-01","date_to":"2026-01-01"},
                    {"sort":"id"},{"include_summary":"yes"},{"unexpected":"x"}):
            self.assertEqual(self.curator_client.get(endpoint,bad).status_code,400)
        self.assertEqual(self.curator_client.get(endpoint+"?sort=oldest&sort=newest").status_code,400)
        self.assertEqual(self.student_client.get(endpoint,params).status_code,403)
