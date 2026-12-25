import csv
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import Client, TestCase
from django.urls import reverse

from .models import Application, Placement, Review
from .roles import CURATOR, ROLE_GROUPS, STUDENT


class ReportFixtures(TestCase):
    fixtures = ["demo_catalog"]

    @classmethod
    def user(cls, name, role=None):
        person = get_user_model().objects.create_user(username=name)
        if role:
            person.groups.add(Group.objects.get(name=ROLE_GROUPS[role]))
        return person

    @classmethod
    def application(cls, name, place, stage=Application.Status.COMPLETED):
        return Application.objects.create(student=cls.user(name, STUDENT), placement_id=place,
            status=stage, motivation="PERSONAL-MOTIVATION",
            return_reason="PRIVATE-APPLICATION-REASON" if stage == Application.Status.RETURNED else "")

    def curator_login(self):
        curator = self.user("QA-curator", CURATOR)
        self.client.force_login(curator)
        return curator

    def change(self, name, pk, data):
        return self.client.post(reverse(name, args=[pk]), data, content_type="application/json")

    def snapshot(self):
        return self.client.get(reverse("curator-analytics")).json()


class RecallReviewTests(ReportFixtures):
    def stats(self, scope="placement"):
        response = self.client.get(reverse(f"{scope}-stats", args=[1]))
        self.assertIn("no-store", response.headers["Cache-Control"])
        return response.json()

    def feed(self, scope="placement"):
        response = self.client.get(reverse(f"{scope}-reviews", args=[1]))
        self.assertIn("no-store", response.headers["Cache-Control"])
        return response.json()

    def catalog_rating(self):
        return next(row for row in self.client.get(reverse("placement-list")).json() if row["id"] == 1)

    def test_explicit_recall_withdraws_public_review_and_republication_restores_new_answers(self):
        original_app = self.application("QA-original-author", 1)
        original = Review.objects.create(application=original_app, status=Review.Status.PUBLISHED, rating=5,
            tasks="Первый текст", actual_pay_rub=0, had_mentor=True)
        other = Review.objects.create(application=self.application("QA-other-author", 1),
            status=Review.Status.PUBLISHED, rating=3, tasks="Другой отзыв", had_mentor=None)
        Review.objects.create(application=self.application("QA-pending-author", 1),
                              rating=1, tasks="Непубличный текст")
        self.assertEqual(self.stats()["average_rating"], 4)
        self.assertEqual(self.stats()["had_mentor"], {"yes": 1, "answered": 1, "percent": 100.0})
        self.assertEqual(self.stats()["average_pay_rub"], 0)
        self.assertEqual(self.catalog_rating()["review_count"], 2)

        curator = self.curator_login()
        self.assertEqual(self.change("review-return", original.pk, {"reason": "Уточнить"}).status_code, 409)
        self.assertEqual(self.change("review-recall", original.pk, {"reason": " "}).status_code, 400)
        recalled = self.change("review-recall", original.pk, {"reason": "  Уточните детали  "})
        self.assertEqual(recalled.status_code, 200)
        self.assertEqual((recalled.json()["id"], recalled.json()["status"], recalled.json()["return_reason"]),
                         (original.pk, "returned", "Уточните детали"))
        self.assertEqual(self.change("review-recall", original.pk, {"reason": "Дубликат"}).status_code, 409)
        self.assertEqual(self.change("review-publish", original.pk, {}).status_code, 409)

        self.client.logout()
        for scope in ("placement", "organization"):
            self.assertEqual(self.feed(scope), [{"rating": 3, "tasks": other.tasks}])
            summary = self.stats(scope)
            self.assertEqual((summary["review_count"], summary["average_rating"], summary["average_pay_rub"],
                summary["pay_answer_count"]), (1, 3, None, 0))
            self.assertEqual(summary["had_mentor"], {"yes": 0, "answered": 0, "percent": None})
        self.assertEqual((self.catalog_rating()["review_count"], self.catalog_rating()["average_rating"]), (1, 3))

        corrected = {"rating": 2, "tasks": "Исправленный опыт", "actual_pay_rub": 0, "had_mentor": False}
        self.client.force_login(other.application.student)
        self.assertEqual(self.change("review-resubmit", original.pk, corrected).status_code, 404)
        self.client.force_login(original_app.student)
        fixed = self.change("review-resubmit", original.pk, corrected)
        self.assertEqual(fixed.status_code, 200)
        self.assertEqual((fixed.json()["id"], fixed.json()["status"], fixed.json()["return_reason"]),
                         (original.pk, "pending", ""))
        self.assertEqual(self.stats()["review_count"], 1)
        self.client.force_login(curator)
        self.assertEqual(self.change("review-publish", original.pk, {}).status_code, 200)
        self.assertEqual(self.change("review-publish", original.pk, {}).status_code, 409)
        self.assertEqual(Review.objects.filter(application=original_app).count(), 1)
        self.client.logout()
        public = self.feed()
        self.assertEqual(len(public), 2)
        self.assertIn({"rating": 2, "tasks": "Исправленный опыт"}, public)
        self.assertTrue(all(set(row) == {"rating", "tasks"} for row in public))
        self.assertEqual(self.stats()["average_rating"], 2.5)
        self.assertEqual(self.stats()["had_mentor"], {"yes": 0, "answered": 1, "percent": 0.0})
        self.assertEqual((self.stats()["average_pay_rub"], self.stats()["pay_answer_count"]), (0, 1))
        self.assertEqual((self.catalog_rating()["review_count"], self.catalog_rating()["average_rating"]), (2, 2.5))

    def test_recall_requires_curator_csrf_published_state_and_existing_row(self):
        row = Review.objects.create(application=self.application("QA-author", 1),
                                    status=Review.Status.PUBLISHED, rating=5, tasks="Опыт")
        pending = Review.objects.create(application=self.application("QA-pending", 1),
                                        rating=4, tasks="Черновик")
        self.assertEqual(self.change("review-recall", row.pk, {"reason": "Причина"}).status_code, 403)
        self.client.force_login(row.application.student)
        self.assertEqual(self.change("review-recall", row.pk, {"reason": "Причина"}).status_code, 403)
        curator = self.curator_login()
        self.assertEqual(self.change("review-recall", pending.pk, {"reason": "Причина"}).status_code, 409)
        self.assertEqual(self.change("review-recall", 999999, {"reason": "Причина"}).status_code, 404)
        self.client = Client(enforce_csrf_checks=True)
        self.client.force_login(curator)
        self.assertEqual(self.change("review-recall", row.pk, {"reason": "Причина"}).status_code, 403)
        row.refresh_from_db()
        self.assertEqual(row.status, Review.Status.PUBLISHED)

    def test_exact_half_up_rounding_and_actual_answer_denominator(self):
        for i in range(16):
            Review.objects.create(application=self.application(f"QA-rating-{i}", 1),
                status=Review.Status.PUBLISHED, rating=4 if i < 2 else 3, tasks="Полевые пробы",
                had_mentor=i == 0, helped_with_report=None, actual_pay_rub=0 if i == 0 else None)
        summary = self.stats()
        self.assertEqual(summary["average_rating"], 3.13)
        self.assertEqual(summary["had_mentor"], {"yes": 1, "answered": 16, "percent": 6.3})
        self.assertEqual(summary["helped_with_report"], {"yes": 0, "answered": 0, "percent": None})
        self.assertEqual((summary["average_pay_rub"], summary["pay_answer_count"]), (0, 1))


class CuratorAnalyticsTests(ReportFixtures):
    def test_roles_empty_report_and_no_data_export(self):
        endpoints = [reverse("curator-analytics"), reverse("curator-analytics-export")]
        for url in endpoints:
            self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.user("QA-student", STUDENT))
        for url in endpoints:
            self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.user("QA-no-role"))
        for url in endpoints:
            self.assertEqual(self.client.get(url).status_code, 403)
        self.curator_login()
        r = self.client.get(endpoints[0])
        self.assertEqual(r.status_code, 200)
        self.assertIn("no-store", r.headers["Cache-Control"])
        d = r.json()
        self.assertEqual((d["application_count"], d["completed_count"], d["review_count"], d["directions"]), (0, 0, 0, []))
        self.assertEqual([x["status"] for x in d["statuses"]], list(Application.Status.values))
        self.assertEqual([x["status"] for x in d["review_statuses"]], list(Review.Status.values))
        for row in d["statuses"] + d["review_statuses"]:
            self.assertEqual((row["count"], row["percent"]), (0, None))
        csv_response = self.client.get(endpoints[1], headers={"Accept": "text/csv"})
        self.assertEqual(csv_response.status_code, 200)
        self.assertIn("text/csv", csv_response.headers["Content-Type"])
        self.assertIn("attachment", csv_response.headers["Content-Disposition"])
        self.assertIn("no-store", csv_response.headers["Cache-Control"])
        rows = list(csv.reader(StringIO(csv_response.content.decode("utf-8-sig")), delimiter=";"))
        self.assertTrue(all(row[-1] == "" for row in rows[1:]))
        self.assertEqual(self.client.get(endpoints[0], {"unexpected": "x"}).status_code, 400)

    def test_aggregate_status_direction_review_counts_and_csv_privacy(self):
        Placement.objects.filter(pk=1).update(direction="ГИС")
        Placement.objects.filter(pk=2).update(direction="  гис  ")
        Placement.objects.filter(pk=3).update(direction="")
        formula = Placement.objects.create(organization=Placement.objects.get(pk=1).organization,
            title="Отдельное место", direction="=SUM(1;2)", min_course=1, skills="Excel", work_format="remote")
        steps = [(1, Application.Status.SUBMITTED), (1, Application.Status.COMPLETED),
                 (2, Application.Status.RETURNED), (2, Application.Status.COMPLETED),
                 (3, Application.Status.APPROVED), (formula.pk, Application.Status.COMPLETED)]
        applications = [self.application(f"PRIVATE-USERNAME-{i}", pk, stage) for i, (pk, stage) in enumerate(steps)]
        Review.objects.create(application=applications[1], rating=5, tasks="SECRET-PUBLIC-REVIEW", status=Review.Status.PUBLISHED)
        Review.objects.create(application=applications[3], rating=1, tasks="SECRET-RETURNED-REVIEW",
                              status=Review.Status.RETURNED, return_reason="PRIVATE-REVIEW-REASON")
        Review.objects.create(application=applications[5], rating=3, tasks="PRIVATE-PENDING-REVIEW")
        # Hidden placements remain part of the curator's historical operation count.
        Placement.objects.filter(pk=1).update(is_published=False)
        self.curator_login()
        d = self.snapshot()
        self.assertEqual((d["application_count"], d["completed_count"], d["review_count"]), (6, 3, 3))
        status_counts = {row["status"]: row["count"] for row in d["statuses"]}
        self.assertEqual(set(status_counts), set(Application.Status.values))
        self.assertEqual(status_counts[Application.Status.COMPLETED], 3)
        self.assertEqual(sum(status_counts.values()), 6)
        self.assertEqual(d["directions"][0], {"direction": "ГИС", "count": 4, "percent": 66.7})
        self.assertEqual([(row["direction"], row["count"]) for row in d["directions"][1:]],
                         [("=SUM(1;2)", 1), (None, 1)])
        self.assertEqual({row["status"]: row["count"] for row in d["review_statuses"]},
                         {str(stage): 1 for stage in Review.Status.values})
        response = self.client.get(reverse("curator-analytics-export"))
        self.assertTrue(response.content.startswith(b"\xef\xbb\xbf"))
        csv_text = response.content.decode("utf-8-sig")
        rows = list(csv.reader(StringIO(csv_text), delimiter=";"))
        self.assertIn(["Направления", "'=SUM(1;2)", "1", "16.7"], rows)
        self.assertIn(["Заявки", "Завершено практик", "3", "50.0"], rows)
        for private in ("PRIVATE-USERNAME", "PERSONAL-MOTIVATION", "PRIVATE-APPLICATION-REASON",
                        "SECRET-PUBLIC-REVIEW", "SECRET-RETURNED-REVIEW", "PRIVATE-REVIEW-REASON", "PRIVATE-PENDING-REVIEW"):
            self.assertNotIn(private, csv_text)
            self.assertNotIn(private, str(d))
        self.assertEqual(response.status_code, 200)
