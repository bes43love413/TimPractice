from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Application, Review


class CatalogFilterTests(TestCase):
    fixtures = ["demo_catalog"]

    def places(self, **filters):
        response = self.client.get(reverse("placement-list"), filters)
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_student_course_is_an_inclusive_threshold(self):
        for course, ids in ((1, [3]), (2, [1, 2, 3]), (6, [1, 2, 3])):
            with self.subTest(course=course):
                self.assertEqual([p["id"] for p in self.places(course=course)], ids)

    def test_filters_can_be_combined_and_return_no_results(self):
        self.assertEqual([p["id"] for p in self.places(course=2, payment="paid", work_format="hybrid")], [2])
        self.assertEqual(self.places(course=1, payment="paid", work_format="hybrid"), [])

    def test_paid_unpaid_and_unknown_are_three_different_conditions(self):
        for payment, ids in (("paid", [2]), ("unpaid", [3]), ("unknown", [1])):
            with self.subTest(payment=payment):
                self.assertEqual([p["id"] for p in self.places(payment=payment)], ids)

    def test_invalid_filters_are_reported(self):
        for key, value in (("course", "x"), ("course", 0), ("course", 7), ("payment", "other")):
            with self.subTest(key=key, value=value):
                response = self.client.get(reverse("placement-list"), {key: value})
                self.assertEqual(response.status_code, 400)
                self.assertIn(key, response.json())

    def test_ratings_include_only_published_reviews_and_are_specific_to_the_place(self):
        for i, (place, status, rating) in enumerate(((1, Review.Status.PUBLISHED, 4),
                (1, Review.Status.PUBLISHED, 5), (1, Review.Status.PENDING, 1),
                (1, Review.Status.RETURNED, 1), (2, Review.Status.PENDING, 3))):
            student = get_user_model().objects.create_user(username=f"catalog-student-{i}")
            application = Application.objects.create(placement_id=place, student=student, status=Application.Status.COMPLETED)
            Review.objects.create(
                application=application, rating=rating, status=status, tasks="Практика",
                return_reason="Уточните описание" if status == Review.Status.RETURNED else "",
            )
        with self.assertNumQueries(1):
            places = self.places()
        self.assertEqual([(p["id"], p["average_rating"], p["review_count"]) for p in places],
                         [(1, 4.5, 2), (2, None, 0), (3, None, 0)])
