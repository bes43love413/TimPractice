from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from .models import Application, Review
from .roles import CURATOR, ROLE_GROUPS


class ReviewModerationEdgeTests(TestCase):
    fixtures = ["demo_catalog"]

    def test_curator_cannot_moderate_missing_review(self):
        User = get_user_model()
        curator = User.objects.create_user(username="missing_review_curator")
        curator.groups.add(Group.objects.get(name=ROLE_GROUPS[CURATOR]))
        student = User.objects.create_user(username="missing_review_student")
        application = Application.objects.create(
            student=student, placement_id=1,
            status=Application.Status.COMPLETED, motivation="Проверка анкеты",
        )
        existing = Review.objects.create(
            application=application, rating=4, tasks="Учёт проб",
        )
        missing_pk = existing.pk + 1
        self.assertFalse(Review.objects.filter(pk=missing_pk).exists())
        self.client.force_login(curator)

        for action, payload in (
            ("review-return", {"reason": "Уточните описание"}),
            ("review-publish", {}),
        ):
            with self.subTest(action=action):
                response = self.client.post(
                    reverse(action, args=[missing_pk]), payload,
                    content_type="application/json",
                )
                self.assertEqual(response.status_code, 404)
                self.assertEqual(Review.objects.count(), 1)
                existing.refresh_from_db()
                self.assertEqual(
                    (existing.status, existing.return_reason, existing.rating, existing.tasks),
                    (Review.Status.PENDING, "", 4, "Учёт проб"),
                )


class ReviewQuestionStatisticsTests(TestCase):
    fixtures = ["demo_catalog"]
    questions = (
        "had_mentor",
        "helped_with_report",
        "offered_employment",
        "stayed_employed",
    )

    def add_review(self, name, placement, answers, *, status=Review.Status.PUBLISHED):
        student = get_user_model().objects.create_user(username=name)
        application = Application.objects.create(
            student=student, placement_id=placement,
            status=Application.Status.COMPLETED, motivation="Учебная анкета",
        )
        return Review.objects.create(
            application=application, rating=4, tasks="Измерение проб",
            status=status, return_reason="Уточните описание" if status == Review.Status.RETURNED else "",
            **dict(zip(self.questions, answers)),
        )

    def check_questions(self, scope, pk, expected_count, expected_answers):
        response = self.client.get(reverse(f"{scope}-stats", args=[pk]))
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["review_count"], expected_count)
        for question, (yes, answered, percent) in zip(self.questions, expected_answers):
            with self.subTest(scope=scope, question=question):
                self.assertEqual(
                    result[question],
                    {"yes": yes, "answered": answered, "percent": percent},
                )

    def test_each_question_uses_its_own_answered_denominator(self):
        # Answers differ independently; null is not an explicit negative answer.
        self.add_review("counts_a", 1, (True, True, True, False))
        self.add_review("counts_b", 1, (False, False, True, None))
        self.add_review("counts_c", 1, (True, True, None, None))
        self.add_review("counts_d", 1, (False, None, None, None))
        # Neither unpublished review may affect any of the four metrics.
        self.add_review("counts_pending", 1, (True, True, True, True), status=Review.Status.PENDING)
        self.add_review("counts_returned", 1, (False, False, False, False), status=Review.Status.RETURNED)
        # Another place belonging to the same organization (demo fixture).
        self.add_review("counts_other_place", 3, (True, False, False, False))

        self.check_questions("placement", 1, 4, (
            (2, 4, 50.0),
            (2, 3, 66.7),
            (2, 2, 100.0),
            (0, 1, 0.0),
        ))
        self.check_questions("organization", 1, 5, (
            (3, 5, 60.0),
            (2, 4, 50.0),
            (2, 3, 66.7),
            (0, 2, 0.0),
        ))

    def test_published_review_without_answers_keeps_all_question_percentages_null(self):
        self.add_review("unknown_all", 2, (None, None, None, None))
        expected = ((0, 0, None),) * len(self.questions)
        for scope in ("placement", "organization"):
            self.check_questions(scope, 2, 1, expected)
