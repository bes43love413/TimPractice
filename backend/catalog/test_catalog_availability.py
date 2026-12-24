from datetime import timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Application, Organization, Placement, PracticeReference, Review
from .roles import CURATOR, ROLE_GROUPS, STUDENT


class CatalogAvailabilityTests(TestCase):
    fixtures = ["demo_catalog"]

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.student = User.objects.create_user(username="availability-student")
        cls.student.groups.add(Group.objects.get(name=ROLE_GROUPS[STUDENT]))
        cls.curator = User.objects.create_user(username="availability-curator")
        cls.curator.groups.add(Group.objects.get(name=ROLE_GROUPS[CURATOR]))
        cls.actual = Organization.objects.create(
            name="Test organization", district="District", description="Test data",
            kind=Organization.Kind.REAL, city="Test city", website="https://example.com/",
        )
        cls.unknown = Organization.objects.create(name="Legacy unknown", district="D", description="Legacy")

    def place(self, **overrides):
        return Placement.objects.create(**{
            "organization": self.actual, "title": "Test place", "direction": "IT",
            "min_course": 1, "work_format": "hybrid", "skills": "SQL",
            "requirements": "Test requirements", **overrides,
        })

    def submit(self, place):
        self.client.force_login(self.student)
        return self.client.post(reverse("student-applications"),
                                {"placement": place.pk, "motivation": "Test"},
                                content_type="application/json")

    def detail(self, place):
        return self.client.get(reverse("placement-detail", args=[place.pk])).json()

    def real_evidence(self):
        today = timezone.localdate()
        return dict(admission_status="open", admission_source="https://example.com/test-admission",
                    admission_checked_on=today, admission_valid_until=today + timedelta(days=2))

    def test_existing_demo_and_three_payment_states(self):
        actual = self.client.get(reverse("placement-list")).json()
        self.assertEqual([(p["id"], p["pay_status"], p["card_type"], p["can_apply"]) for p in actual],
                         [(1, "unknown", "demo", True), (2, "paid", "demo", True), (3, "unpaid", "demo", True)])
        self.assertTrue(all(p["organization"]["kind"] == "demo" for p in actual))
        for payment, pk in (("unknown", 1), ("paid", 2), ("unpaid", 3)):
            self.assertEqual([p["id"] for p in self.client.get(reverse("placement-list"),
                                                             {"payment": payment}).json()], [pk])
        self.assertEqual(self.submit(Placement.objects.get(pk=1)).status_code, 201)

    def test_only_real_places_with_current_confirmation_can_receive_applications(self):
        unknown = self.place(title="Unknown status")
        closed = self.place(title="Closed", admission_status="closed")
        no_evidence = self.place(title="Opened but no evidence", admission_status="open")
        legacy = self.place(title="Unknown organization", organization=self.unknown, **self.real_evidence())
        expired = self.place(title="Expired", admission_status="open", admission_source="https://example.com/history",
                             admission_checked_on=timezone.localdate() - timedelta(days=5),
                             admission_valid_until=timezone.localdate() - timedelta(days=1))
        future = self.place(title="Future claim", admission_status="open", admission_source="https://example.com/future",
                            admission_checked_on=timezone.localdate() + timedelta(days=1),
                            admission_valid_until=timezone.localdate() + timedelta(days=2))
        invalid_url = self.place(title="Invalid source", **{
            **self.real_evidence(), "admission_source": "javascript:alert(1)"})
        for row in (unknown, closed, no_evidence, legacy, expired, future, invalid_url):
            with self.subTest(place=row.title):
                data = self.detail(row)
                self.assertFalse(data["can_apply"])
                self.assertEqual(self.submit(row).status_code, 400)
        self.assertFalse(Application.objects.exists())
        confirmed = self.place(title="Confirmed", **self.real_evidence())
        data = self.detail(confirmed)
        self.assertEqual((data["card_type"], data["can_apply"], data["pay_status"]), ("vacancy", True, "unknown"))
        self.assertEqual(data["organization"]["city"], "Test city")
        self.assertEqual(data["organization"]["website"], "https://example.com/")
        self.assertEqual(data["requirements"], "Test requirements")
        self.assertEqual(self.submit(confirmed).status_code, 201)
        confirmed.admission_status = "closed"
        confirmed.save(update_fields=["admission_status"])
        self.assertEqual(self.submit(confirmed).status_code, 400)
        self.assertEqual(Application.objects.count(), 1)

    def test_reference_never_becomes_a_vacancy_even_if_status_is_forced(self):
        place = self.place()
        PracticeReference.objects.create(key="reference-test", placement=place, kind="base", summary="Source example",
                                        sources=[{"label": "Test", "url": "https://example.com/history", "date": None}])
        Placement.objects.filter(pk=place.pk).update(**self.real_evidence())
        row = self.detail(place)
        self.assertEqual(row["card_type"], "reference")
        self.assertFalse(row["can_apply"])
        self.assertEqual(self.submit(place).status_code, 400)
        ref = PracticeReference.objects.get(pk="reference-test")
        with self.assertRaises(ValidationError):
            ref.full_clean()

    def test_hidden_places_and_organizations_excluded_from_all_public_endpoints(self):
        one, two, three = [Placement.objects.get(pk=i) for i in (1, 2, 3)]
        app = Application.objects.create(student=self.student, placement=one, status="completed", motivation="Work")
        Review.objects.create(application=app, rating=5, tasks="Private when hidden", status="published")
        one.is_published = False
        one.save(update_fields=["is_published"])
        Organization.objects.filter(pk=two.organization_id).update(is_published=False)

        self.assertEqual([p["id"] for p in self.client.get(reverse("placement-list")).json()], [three.pk])
        results = self.client.get(reverse("placement-match"), {"course": 6}).json()["results"]
        self.assertEqual([row["placement"]["id"] for row in results], [three.pk])
        for place in (one, two):
            for name in ("placement-detail", "placement-reviews", "placement-stats"):
                self.assertEqual(self.client.get(reverse(name, args=[place.pk])).status_code, 404)
            self.assertEqual(self.submit(place).status_code, 400)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("organization-stats", args=[two.organization_id])).status_code, 404)
        public = self.client.get(reverse("organization-stats", args=[one.organization_id])).json()
        self.assertEqual(public["review_count"], 0)

        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse("student-applications")).json()[0]["id"], app.pk)
        self.assertEqual(len(self.client.get(reverse("student-reviews")).json()), 1)
        self.client.force_login(self.curator)
        self.assertEqual(self.client.get(reverse("curator-applications")).json()[0]["id"], app.pk)

    def test_existing_application_can_complete_after_admission_closes(self):
        place = self.place(**self.real_evidence())
        self.assertEqual(self.submit(place).status_code, 201)
        app = Application.objects.get()
        self.client.force_login(self.curator)
        approve = self.client.post(reverse("application-approve", args=[app.pk]), {}, content_type="application/json")
        self.assertEqual(approve.status_code, 200)
        place.admission_status, place.is_published = "closed", False
        place.save()
        complete = self.client.post(reverse("application-complete", args=[app.pk]), {}, content_type="application/json")
        self.assertEqual(complete.json()["status"], "completed")
        self.client.force_login(self.student)
        review = self.client.post(reverse("student-reviews"),
                                  {"application": app.pk, "rating": 4, "tasks": "Tasks"},
                                  content_type="application/json")
        self.assertEqual(review.status_code, 201)

    def test_model_and_database_constraints(self):
        invalid = self.place(admission_status="open")
        with self.assertRaises(ValidationError) as caught:
            invalid.full_clean()
        self.assertIn("admission_source", caught.exception.message_dict)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Placement.objects.filter(pk=invalid.pk).update(admission_status="invalid")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Organization.objects.filter(pk=self.actual.pk).update(kind="invalid")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Placement.objects.filter(pk=invalid.pk).update(admission_checked_on=timezone.localdate(),
                                                           admission_valid_until=timezone.localdate()-timedelta(days=1))
        ref = PracticeReference(key="bad", placement=invalid, kind="base", summary="Test",
                                sources=[{"label": "Source", "url": "javascript:alert(1)", "date": "invalid"}])
        with self.assertRaises(ValidationError):
            ref.full_clean()
        invalid.admission_status = "unknown"
        invalid.save()
        ref.sources = [{"label": "Source", "url": "https://example.com/", "date": "2025-01-01"}]
        ref.full_clean()


class CatalogAdminTests(TestCase):
    fixtures = ["demo_catalog"]

    @classmethod
    def setUpTestData(cls):
        call_command("demo_accounts", stdout=StringIO())
        User = get_user_model()
        cls.curator = User.objects.get(username="demo_curator")
        cls.student = User.objects.get(username="demo_student")
        cls.staff = User.objects.create_user(username="unassigned-staff", is_staff=True)

    def test_curator_manages_catalog_but_not_unrelated_admin_objects(self):
        self.client.force_login(self.curator)
        for name in ("organization", "placement", "practicereference"):
            self.assertEqual(self.client.get(reverse(f"admin:catalog_{name}_changelist")).status_code, 200)
            self.assertEqual(self.client.get(reverse(f"admin:catalog_{name}_add")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:auth_user_changelist")).status_code, 403)
        self.assertFalse(self.curator.is_superuser)
        self.assertFalse(self.curator.has_perm("catalog.change_application"))

        result = self.client.post(reverse("admin:catalog_organization_add"), {
            "name": "Admin real organization", "kind": "real", "description": "Test",
            "district": "D", "city": "Example", "website": "https://example.com/",
            "info_source": "https://example.com/about", "info_checked_on": "", "is_published": "on",
        })
        self.assertEqual(result.status_code, 302)
        org = Organization.objects.get(name="Admin real organization")
        payload = {"organization": org.pk, "title": "Admin place", "direction": "IT",
                   "requirements": "Requirement", "skills": "SQL", "min_course": "2",
                   "work_format": "hybrid", "stipend_rub": "0", "is_published": "on",
                   "admission_status": "open", "admission_source": "", "admission_checked_on": "",
                   "admission_valid_until": ""}
        result = self.client.post(reverse("admin:catalog_placement_add"), payload)
        self.assertEqual(result.status_code, 200)
        self.assertIn("admission_source", result.context["adminform"].form.errors)
        self.assertFalse(Placement.objects.filter(title="Admin place").exists())
        payload["admission_status"] = "unknown"
        self.assertEqual(self.client.post(reverse("admin:catalog_placement_add"), payload).status_code, 302)
        place = Placement.objects.get(title="Admin place")
        result = self.client.post(reverse("admin:catalog_practicereference_add"), {
            "key": "admin-source", "placement": place.pk, "kind": "base", "summary": "Example",
            "sources": '[{"label":"Example","url":"https://example.com/","date":null}]', "checked_on": "",
        })
        self.assertEqual(result.status_code, 302)
        self.assertFalse(PracticeReference.objects.get(pk="admin-source").placement.can_apply)

    def test_student_and_unassigned_staff_cannot_edit_sources(self):
        for account, status in ((self.student, 302), (self.staff, 403)):
            self.client.force_login(account)
            for name in ("organization", "placement", "practicereference"):
                self.assertEqual(self.client.get(reverse(f"admin:catalog_{name}_add")).status_code, status)
