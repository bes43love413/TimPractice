from datetime import date
from io import StringIO
from urllib.parse import urlparse

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import TestCase

from .models import Application, Organization, Placement, PracticeReference, Review
from .roles import ROLE_GROUPS, STUDENT


class PartnerCatalogTests(TestCase):
    fixtures = ["demo_catalog"]

    def load(self):
        out = StringIO()
        call_command("load_partner_catalog", stdout=out, stderr=out)
        return out.getvalue()

    def test_import_adds_only_sourced_places(self):
        original = list(Placement.objects.values())
        self.assertIn("Добавлено: 31.", self.load())
        self.assertEqual(list(Placement.objects.filter(id__in=[1, 2, 3]).values()), original)
        self.assertEqual((Organization.objects.count(), Placement.objects.count()), (32, 34))
        self.assertEqual((Application.objects.count(), Review.objects.count()), (0, 0))
        for ref in PracticeReference.objects.select_related("placement"):
            self.assertTrue(ref.sources and ref.summary)
            self.assertIsNone(ref.placement.min_course)
            self.assertIsNone(ref.placement.stipend_rub)
            for src in ref.sources:
                self.assertEqual(urlparse(src["url"]).scheme, "https")
                self.assertTrue(src["label"] and urlparse(src["url"]).hostname)
                if src["date"]:
                    date.fromisoformat(src["date"])

    def test_rerun_preserves_edits_and_references(self):
        self.load()
        ref = PracticeReference.objects.select_related("placement__organization").get(pk="dolgovgroup")
        place = ref.placement
        org = place.organization
        org.description = "Локальное уточнение"
        org.save()
        place.title = "Новое название"
        place.save()
        ref.summary = "Локальное описание"
        ref.save()
        result = self.load()
        self.assertIn("Добавлено: 0. Уже загружено: 31.", result)
        ref.refresh_from_db()
        self.assertEqual((ref.summary, ref.placement.title, ref.placement.organization.description),
                         ("Локальное описание", "Новое название", "Локальное уточнение"))
        self.assertEqual(Placement.objects.count(), 34)

    def test_unrelated_same_name_is_not_adopted(self):
        org = Organization.objects.create(name="Группа «Эталон»", district="Своя площадка", description="Свой текст")
        self.assertIn("Конфликтов имён: 1.", self.load())
        self.assertFalse(org.placements.exists())
        org.refresh_from_db()
        self.assertEqual(org.description, "Свой текст")

    def test_api_details_filters_and_matching(self):
        self.load()
        pk = PracticeReference.objects.get(pk="croc").placement_id
        detail = self.client.get(f"/api/placements/{pk}/").json()
        self.assertEqual(detail["reference"]["kind"], "base")
        self.assertEqual(len(detail["reference"]["sources"]), 2)
        self.assertIsNone(detail["min_course"])
        self.assertIsNone(detail["work_format"])
        self.assertNotIn("reference", self.client.get("/api/placements/1/").json())
        filtered = self.client.get("/api/placements/", {"work_format": "onsite"}).json()
        self.assertNotIn(pk, [p["id"] for p in filtered])
        results = self.client.get("/api/placements/match/", {"course": 1, "work_format": "onsite",
                                  "min_stipend_rub": 0}).json()["results"]
        candidate = next(r for r in results if r["placement"]["id"] == pk)
        self.assertEqual([c["status"] for c in candidate["criteria"]], ["unknown", "unknown"])
        self.assertEqual(candidate["score_percent"], 0)

    def test_reference_cannot_receive_an_application(self):
        self.load()
        user = get_user_model().objects.create_user(username="partner_student")
        user.groups.add(Group.objects.get(name=ROLE_GROUPS[STUDENT]))
        self.client.force_login(user)
        pk = PracticeReference.objects.get(pk="ekoniva").placement_id
        def submit(place):
            return self.client.post("/api/applications/", {"placement": place, "motivation": "Практика"},
                                    content_type="application/json")
        self.assertEqual(submit(pk).status_code, 400)
        self.assertFalse(Application.objects.exists())
        self.assertEqual(submit(1).status_code, 201)
