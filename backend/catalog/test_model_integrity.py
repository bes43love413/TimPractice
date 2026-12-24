from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase

from .models import Application, Organization, Placement, Review


class ModelIntegrityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.student = user_model.objects.create_user(username="model_student")
        cls.other = user_model.objects.create_user(username="model_other")
        cls.organization = Organization.objects.create(
            name="Model organization", district="District", description="Description")
        cls.placement = Placement.objects.create(
            organization=cls.organization, title="Internship", direction="Agronomy",
            min_course=1, work_format=Placement.Format.ONSITE, skills="SQL",
            stipend_rub=None)
        cls.application = Application.objects.create(
            student=cls.student, placement=cls.placement, motivation="Motivation",
            status=Application.Status.COMPLETED)
        cls.review = Review.objects.create(
            application=cls.application, rating=1, tasks="Tasks")

    def rejected(self, constraint, change):
        with self.assertRaisesMessage(IntegrityError, constraint), transaction.atomic():
            change()

    def test_format_and_course_domains(self):
        for value in ("onsite", "hybrid", "remote"):
            with self.subTest(work_format=value):
                Placement.objects.filter(pk=self.placement.pk).update(work_format=value)
        for value in ("", "unknown", "ONSITE"):
            with self.subTest(work_format=value):
                self.rejected("placement_valid_work_format", lambda:
                              Placement.objects.filter(pk=self.placement.pk).update(work_format=value))
        # The catalog branch allows a missing course/format; the current model
        # still disallows NULL in these columns. The choices check permits NULL
        # and deliberately does not change the main branch's nullability.
        for value in (1, 6):
            Placement.objects.filter(pk=self.placement.pk).update(min_course=value)
        for value in (0, 7):
            self.rejected("placement_course_1_to_6", lambda:
                          Placement.objects.filter(pk=self.placement.pk).update(min_course=value))

    def test_application_status_and_reason_must_agree(self):
        rows = Application.objects.filter(pk=self.application.pk)
        for value in ("submitted", "approved", "completed"):
            rows.update(status=value, return_reason="")
            self.rejected("application_return_reason_consistent", lambda:
                          rows.update(return_reason="Historical reason misplaced"))
        self.rejected("application_valid_status", lambda: rows.update(status="undefined"))
        for blank in ("", "   ", "\t\n\r", "\u00a0\u2003\u3000"):
            with self.subTest(reason=repr(blank)):
                self.rejected("application_return_reason_consistent", lambda:
                              rows.update(status="returned", return_reason=blank))
        rows.update(status="returned", return_reason="Clarification")
        self.rejected("application_return_reason_consistent", lambda:
                      rows.update(status="submitted"))
        rows.update(status="submitted", return_reason="")
        self.assertEqual(rows.get().return_reason, "")

    def test_review_status_and_reason_must_agree(self):
        rows = Review.objects.filter(pk=self.review.pk)
        for value in ("pending", "published"):
            rows.update(status=value, return_reason="")
            self.rejected("review_return_reason_consistent", lambda:
                          rows.update(return_reason="Old reason"))
        self.rejected("review_valid_status", lambda: rows.update(status="undefined"))
        for blank in ("", "   ", "\t\n\r", "\u00a0\u2003\u3000"):
            with self.subTest(reason=repr(blank)):
                self.rejected("review_return_reason_consistent", lambda:
                              rows.update(status="returned", return_reason=blank))
        rows.update(status="returned", return_reason="Clarification")
        self.rejected("review_return_reason_consistent", lambda:
                      rows.update(status="pending"))
        rows.update(status="pending", return_reason="")
        self.assertEqual(rows.get().return_reason, "")

    def test_employment_answers_have_three_distinct_values(self):
        rows = Review.objects.filter(pk=self.review.pk)
        for offered in (None, False, True):
            for stayed in (None, False, True):
                with self.subTest(offered=offered, stayed=stayed):
                    update = lambda: rows.update(offered_employment=offered, stayed_employed=stayed)
                    if offered is False and stayed is True:
                        self.rejected("review_employment_consistent", update)
                    else:
                        update()
                        row = rows.get()
                        self.assertEqual((row.offered_employment, row.stayed_employed), (offered, stayed))

    def test_nullable_payment_is_distinct_from_zero(self):
        placement_rows = Placement.objects.filter(pk=self.placement.pk)
        review_rows = Review.objects.filter(pk=self.review.pk)
        for amount in (None, 0, 25000):
            placement_rows.update(stipend_rub=amount)
            review_rows.update(actual_pay_rub=amount)
            self.assertEqual(placement_rows.get().stipend_rub, amount)
            self.assertEqual(review_rows.get().actual_pay_rub, amount)
        for rows, field in ((placement_rows, "stipend_rub"), (review_rows, "actual_pay_rub")):
            with self.assertRaises(IntegrityError), transaction.atomic():
                rows.update(**{field: -1})

    def test_existing_rating_bounds(self):
        rows = Review.objects.filter(pk=self.review.pk)
        for rating in (1, 5):
            rows.update(rating=rating)
        for rating in (0, 6):
            self.rejected("review_rating_1_to_5", lambda: rows.update(rating=rating))

    def test_cardinalities_and_unique_keys(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Organization.objects.create(name=self.organization.name, district="Other", description="D")
        original = dict(organization=self.organization, title=self.placement.title,
                        direction="IT", min_course=2, work_format="remote", skills="SQL")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Placement.objects.create(**original)
        second_org = Organization.objects.create(name="Second organization", district="D", description="D")
        second_place = Placement.objects.create(**{**original, "organization": second_org})
        with self.assertRaises(IntegrityError), transaction.atomic():
            Application.objects.create(student=self.student, placement=self.placement, motivation="Duplicate")
        # A student may apply to another place; another student may apply to the same place.
        Application.objects.create(student=self.student, placement=second_place, motivation="Other")
        Application.objects.create(student=self.other, placement=self.placement, motivation="Other")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Review.objects.create(application=self.application, rating=3, tasks="Duplicate")
        self.assertEqual(self.organization.placements.count(), 1)
        self.assertEqual(self.placement.applications.count(), 2)
        self.assertEqual(self.student.practice_applications.count(), 2)
        self.application.refresh_from_db()
        self.assertEqual(self.application.review.pk, self.review.pk)

    def test_relations_are_required_and_protected(self):
        for row in (self.organization, self.placement, self.student, self.application):
            with self.subTest(model=type(row).__name__), self.assertRaises(ProtectedError):
                row.delete()
        # SQLite defers foreign-key enforcement until commit; explicitly check
        # constraints before leaving our nested savepoint.
        for model, relation in (
            (Placement, "organization_id"), (Application, "student_id"),
            (Application, "placement_id"), (Review, "application_id")
        ):
            row = {Placement: self.placement, Application: self.application, Review: self.review}[model]
            with self.subTest(relation=relation):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    model.objects.filter(pk=row.pk).update(**{relation: 999999})
                    connection.check_constraints(table_names=[model._meta.db_table])
                with self.assertRaises(IntegrityError), transaction.atomic():
                    model.objects.filter(pk=row.pk).update(**{relation: None})
