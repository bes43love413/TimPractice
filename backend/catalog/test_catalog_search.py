from io import StringIO
from urllib.parse import urlparse

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .models import Application, Organization, Placement, Review


class ServerCatalogTests(TestCase):
    fixtures = ["demo_catalog"]

    def setUp(self):
        self.url = reverse("placement-list")

    def get(self, **filters):
        response = self.client.get(self.url, filters)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def place(self, **overrides):
        defaults = {
            "organization": Organization.objects.get(pk=1), "title": "Additional place",
            "direction": "IT", "min_course": 1, "work_format": "hybrid", "skills": "SQL",
        }
        defaults.update(overrides)
        return Placement.objects.create(**defaults)

    def test_multiword_search_is_unicode_case_insensitive_and_order_independent(self):
        for query in ("SQL Таблицы", "ТАБЛИЦЫ sql", "  кЛиНсКиЙ, SQL  ", "дОлина информатика"):
            with self.subTest(query=query):
                self.assertEqual([p["id"] for p in self.get(q=query)], [2])
        self.assertEqual([p["id"] for p in self.get(search="Таблицы SQL")], [2])
        self.assertEqual(self.get(q="SQL лаборатории"), [])
        self.assertEqual(self.get(q="   "), self.get())

        organization = Organization.objects.create(
            name="Ёлочка", district="Красный район", city="Тверь", description="Обработка снимков",
        )
        place = self.place(organization=organization, title="План [A+B] %_", requirements="Ведение журнала")
        for query in ("ЕЛОЧКА ЖУРНАЛА", "ЖУРНАЛА ёлочка", "SQL ТвЕРЬ снимков", "[A+B] %_"):
            with self.subTest(query=query):
                self.assertEqual([p["id"] for p in self.get(q=query)], [place.pk])
        self.assertEqual(self.get(q=".*"), [])
        self.assertEqual(self.get(q="--' OR 1=1"), [])

    def test_combined_course_direction_format_city_payment_and_minimum(self):
        org = Organization.objects.get(pk=2)
        org.city = "Тверь"
        org.save(update_fields=["city"])
        params = dict(course=2, direction="пРИКЛадная информатика", work_format="hybrid",
                      city="твЕРЬ", district="клинский округ", pay_status="paid",
                      min_stipend_rub=25000, q="SQL Таблицы")
        self.assertEqual([p["id"] for p in self.get(**params)], [2])
        self.assertEqual(self.get(**{**params, "course": 1}), [])
        self.assertEqual(self.get(**{**params, "min_stipend_rub": 25001}), [])
        self.assertEqual(self.get(**{**params, "city": "Клинский округ"}), [])
        self.assertEqual(self.get(**{**params, "direction": "Информатика"}), [])
        self.assertEqual([p["id"] for p in self.get(district="клинский округ")], [2])
        self.assertEqual(self.get(city="Дмитровский округ"), [])
        self.assertEqual(self.get(city=""), self.get())

    def test_official_direction_filter_and_legacy_exact_topics(self):
        protected = self.place(title="Protection",direction="Защита растений",min_course=2,stipend_rub=5000)
        selection = self.place(title="Seed",direction="Селекция и семеноводство",min_course=3)
        vegetable = self.place(title="Vegetable",direction="Овощеводство",min_course=2)
        ambiguous = self.place(title="Digital",direction="Цифровые технологии в АПК")
        self.place(title="Unrelated",direction="Защита растений и животных")
        self.place(title="Hidden",direction="Защита растений",is_published=False)
        agronomy = self.get(direction="аГрОнОмИя")
        self.assertEqual([p["id"] for p in agronomy],[1,3,protected.pk,selection.pk])
        self.assertEqual([p["id"] for p in self.get(direction="Защита растений")],[protected.pk])
        self.assertEqual([p["id"] for p in self.get(direction="Садоводство")],[vegetable.pk])
        self.assertEqual([p["id"] for p in self.get(direction="Цифровые технологии в АПК")],[ambiguous.pk])
        self.assertEqual([p["id"] for p in self.get(direction="Прикладная информатика")],[2])
        self.assertEqual(self.get(direction="Гидрометеорология"),[])
        self.assertEqual(self.get(direction="Агрономия",work_format="remote"),[])
        combined = self.get(direction="Агрономия",course=2,work_format="hybrid",pay_status="paid",
                            min_stipend_rub=5000,page=1,page_size=1)
        self.assertEqual(combined["count"],1)
        self.assertEqual([p["id"] for p in combined["results"]],[protected.pk])
        self.assertEqual(combined["results"][0]["direction"],"Защита растений")
        self.assertIn("Защита растений",combined["facets"]["direction"])
        page = self.get(direction="Агрономия",page=2,page_size=2)
        self.assertEqual((page["count"],page["pages"],[p["id"] for p in page["results"]]),
                         (4,2,[protected.pk,selection.pk]))

    def test_payment_minimum_distinguishes_null_from_zero_and_alias(self):
        self.assertEqual([p["id"] for p in self.get(min_stipend_rub=0)], [2, 3])
        self.assertEqual([p["id"] for p in self.get(min_stipend_rub=1)], [2])
        self.assertEqual([p["id"] for p in self.get(pay_status="unknown")], [1])
        self.assertEqual([p["id"] for p in self.get(pay_status="unpaid", min_stipend_rub=0)], [3])
        self.assertEqual(self.get(pay_status="unknown", min_stipend_rub=0), [])
        self.assertEqual(self.get(payment="paid"), self.get(pay_status="paid"))
        self.assertEqual(self.get(payment="paid", pay_status="paid"), self.get(payment="paid"))

    def test_legacy_arrays_and_opt_in_page_shape_empty_and_clamped(self):
        self.assertIsInstance(self.get(), list)
        self.assertIsInstance(self.get(q="SQL"), list)
        self.assertIsInstance(self.get(sort="payment"), list)
        page = self.get(page_size=2, page=1, sort="catalog")
        self.assertEqual((page["count"], page["page"], page["pages"], page["page_size"]), (3, 1, 2, 2))
        self.assertEqual([p["id"] for p in page["results"]], [1, 2])
        self.assertIsNone(page["previous"])
        self.assertIsNotNone(page["next"])
        link = urlparse(page["next"])
        second = self.client.get(link.path + "?" + link.query).json()
        self.assertEqual([p["id"] for p in second["results"]], [3])
        self.assertEqual(second["page"], 2)
        self.assertIsNone(second["next"])
        self.assertIsNotNone(second["previous"])
        self.assertEqual(self.get(page_size=2, page=999)["page"], 2)
        self.assertEqual(self.get(page_size=2)["page"], 1)
        self.assertEqual(self.get(page=1)["page_size"], 6)
        empty = self.get(page=9, q="несуществующее слово")
        self.assertEqual((empty["count"], empty["page"], empty["pages"], empty["results"]), (0, 1, 1, []))
        self.assertIsNone(empty["next"])
        self.assertIsNone(empty["previous"])

    def test_facets_are_based_on_visible_base_filters_not_just_page(self):
        real = Organization.objects.get(pk=2)
        real.city = "Клин"
        real.save(update_fields=["city"])
        hidden = Organization.objects.get(pk=1)
        hidden.city = "Скрытый город"
        hidden.is_published = False
        hidden.save(update_fields=["city", "is_published"])
        other_org = Organization.objects.create(name="Extra", district="D", city="Тверь", description="Test")
        self.place(organization=other_org, title="Hidden", direction="Hidden direction", is_published=False)
        page = self.get(page_size=1, q="никто")
        self.assertEqual(page["results"], [])
        self.assertEqual(page["facets"], {"direction": ["Прикладная информатика"],
                                          "district": ["Клинский округ"], "city": ["Клин"]})
        page = self.get(page_size=1, work_format="hybrid")
        self.assertEqual(page["count"], 1)
        self.assertEqual(page["facets"]["city"], ["Клин"])

    def test_stable_natural_title_and_numeric_sorting_with_unknown_last(self):
        first = self.place(title="Тест 2", stipend_rub=25000)
        second = self.place(title="тест 10", stipend_rub=0)
        third = self.place(title="ТЕСТ 2", stipend_rub=25000)
        fourth = self.place(title="Тест 12", stipend_rub=None)
        ordered = [first.pk, third.pk, second.pk, fourth.pk]
        self.assertEqual([p["id"] for p in self.get(q="тест", sort="title")], ordered)
        self.assertEqual([p["id"] for p in self.get(q="тест", sort="payment")], ordered)
        pages = [self.get(q="тест", sort="payment", page=i, page_size=1)["results"][0]["id"]
                 for i in range(1, 5)]
        self.assertEqual(pages, ordered)
        payment = self.get(sort="payment")
        known = [row for row in payment if row["stipend_rub"] is not None]
        self.assertEqual([row["stipend_rub"] for row in known], sorted(
            [row["stipend_rub"] for row in known], reverse=True))
        self.assertTrue(all(row["stipend_rub"] is None for row in payment[len(known):]))

    def test_rating_sort_uses_only_published_rows_and_stable_ties(self):
        User = get_user_model()
        for index, (pk, rating, status) in enumerate(((1, 4, "published"), (1, 5, "published"),
                                                        (2, 5, "published"), (2, 1, "pending"),
                                                        (3, 4, "returned"))):
            user = User.objects.create_user(username=f"sort-catalog-{index}")
            app = Application.objects.create(student=user, placement_id=pk, motivation="Test", status="completed")
            Review.objects.create(application=app, rating=rating, tasks="Study", status=status,
                                  return_reason="Clarify" if status=="returned" else "")
        expected = [(2, 5.0, 1), (1, 4.5, 2), (3, None, 0)]
        self.assertEqual([(p["id"], p["average_rating"], p["review_count"]) for p in self.get(sort="rating")],
                         expected)
        results = [self.get(sort="rating", page=i, page_size=1)["results"][0]["id"] for i in range(1,4)]
        self.assertEqual(results, [2,1,3])

    def test_invalid_parameters_and_duplicate_values_use_existing_error_contract(self):
        invalid = (
            ("course=2.0", "course"), ("course=7","course"), ("work_format=home","work_format"),
            ("payment=bad","payment"), ("pay_status=bad","pay_status"),
            ("payment=paid&pay_status=unpaid", "pay_status"), ("min_stipend_rub=-1","min_stipend_rub"),
            ("min_stipend_rub=1.5","min_stipend_rub"), ("min_stipend_rub=2147483648","min_stipend_rub"),
            ("sort=invalid", "sort"), ("page=0","page"), ("page=1.5","page"),
            ("page_size=0","page_size"), ("page_size=101","page_size"),
            ("q=one&search=two","q"), ("q=one&q=two","q"), ("extra=1","extra"),
        )
        for query, field in invalid:
            with self.subTest(query=query):
                response = self.client.get(self.url + "?" + query)
                self.assertEqual(response.status_code, 400, response.content)
                body = response.json()
                self.assertEqual(body["code"], "validation_error")
                self.assertIn(field, body["errors"])
        words = " ".join(f"w{i}" for i in range(33))
        response = self.client.get(self.url, {"q": words})
        self.assertEqual(response.status_code, 400)
        self.assertIn("q", response.json()["errors"])

    def test_actual_reference_catalog_and_bounded_sql_queries(self):
        call_command("load_partner_catalog", stdout=StringIO())
        self.assertEqual(len(self.get()), 34)
        before = self.get()
        self.assertEqual(sum(row["card_type"] == "reference" for row in before), 31)
        self.assertEqual(sum(row["can_apply"] for row in before), 3)
        one = self.get(q="1С КОРМОВ")
        self.assertEqual(len(one), 1)
        self.assertIn("ДолговГрупп", one[0]["organization"]["name"])
        self.assertEqual(self.get(q="кормов 1с"), one)
        self.assertEqual(len(self.get(city="черноголовка")), 1)
        with self.assertNumQueries(3):
            first = self.get(page=1, page_size=6, sort="title")
        self.assertEqual(first["count"], 34)
        self.assertEqual(first["pages"], 6)
        self.assertTrue(first["facets"]["city"])
        ids = []
        for n in range(1, 7):
            with self.assertNumQueries(3):
                page = self.get(page=n, page_size=6, sort="title")
            ids += [row["id"] for row in page["results"]]
        self.assertEqual(len(ids), 34)
        self.assertEqual(len(set(ids)), 34)
        self.assertEqual(ids, [row["id"] for row in self.get(sort="title")])
        self.assertEqual(len(self.get(pay_status="unknown")), 32)
        self.assertEqual(len(self.get(min_stipend_rub=0)), 2)
        self.assertTrue(all(row["card_type"]=="demo" for row in self.get(course=6)))
        # Public API does not create data or requests.
        self.assertEqual(Application.objects.count(), 0)
        self.assertEqual(Review.objects.count(), 0)
