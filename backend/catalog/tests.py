from io import StringIO
from django.contrib.auth import authenticate, get_user_model
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from .models import Application, Placement, Review


class CatalogTests(TestCase):
    fixtures = ["demo_catalog"]

    def test_list_contains_places_not_just_companies(self):
        data = self.client.get(reverse("placement-list")).json()
        self.assertEqual(len(data), 3)
        self.assertEqual(len({p["organization"]["id"] for p in data}), 2)

    def test_pay_unknown_and_unpaid_remain_distinct(self):
        self.assertIsNone(self.client.get("/api/placements/1/").json()["stipend_rub"])
        self.assertEqual(self.client.get("/api/placements/3/").json()["stipend_rub"], 0)

    def test_filter(self):
        data = self.client.get("/api/placements/", {"work_format": "hybrid"}).json()
        self.assertEqual([p["id"] for p in data], [2])

    def test_remote_filter_returns_empty_list(self):
        response = self.client.get("/api/placements/?work_format=remote")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_unknown_format(self):
        self.assertEqual(self.client.get("/api/placements/?work_format=oops").status_code, 400)

    def test_missing_placement(self):
        self.assertEqual(self.client.get("/api/placements/999/").status_code, 404)

    def test_catalog_is_read_only(self):
        self.assertEqual(self.client.post("/api/placements/", {}).status_code, 405)
        self.assertEqual(self.client.delete("/api/placements/1/").status_code, 405)

    def test_one_review_per_application_and_rating_bounds(self):
        user = get_user_model().objects.create_user(username="tester")
        application = Application.objects.create(placement=Placement.objects.get(pk=1), student=user)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Review.objects.create(application=application, rating=6, tasks="Наблюдения")
        Review.objects.create(application=application, rating=5, tasks="Наблюдения")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Review.objects.create(application=application, rating=4, tasks="Отбор проб")

    def test_demo_roles_authenticate_and_have_distinct_permissions(self):
        out = StringIO()
        call_command("demo_accounts", stdout=out)
        accounts = {}
        for line in out.getvalue().splitlines():
            label, password = line.split(". Начальный пароль: ")
            username = label.split()[-1]
            accounts[username] = authenticate(username=username, password=password)
        self.assertFalse(accounts["demo_student"].has_perm("catalog.change_placement"))
        self.assertTrue(accounts["demo_curator"].has_perm("catalog.change_placement"))
        self.assertFalse(accounts["demo_curator"].has_perm("catalog.change_application"))
        self.assertFalse(accounts["demo_curator"].is_superuser)
        again = StringIO()
        call_command("demo_accounts", stdout=again)
        self.assertNotIn("Начальный пароль", again.getvalue())
