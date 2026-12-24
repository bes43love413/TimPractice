from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import Client, TestCase
from django.urls import reverse

from .models import Application, Review
from .roles import CURATOR, ROLE_GROUPS, STUDENT


class ReviewFlowTests(TestCase):
    fixtures = ["demo_catalog"]

    @classmethod
    def setUpTestData(cls):
        def user(name, role):
            person = get_user_model().objects.create_user(username=name)
            person.groups.add(Group.objects.get(name=ROLE_GROUPS[role]))
            return person

        cls.student = user("intern", STUDENT)
        cls.another = user("peer", STUDENT)
        cls.curator = user("advisor", CURATOR)
        cls.app = Application.objects.create(student=cls.student, placement_id=1,
                                             status=Application.Status.COMPLETED, motivation="Почвенный анализ")

    def post(self, url, payload):
        return self.client.post(url, payload, content_type="application/json")

    def create(self, **overrides):
        data = {"application": self.app.pk, "rating": 4, "tasks": "Определяла кислотность проб", **overrides}
        return self.post(reverse("student-reviews"), data)

    def test_only_completed_owned_application_and_only_once(self):
        self.client.force_login(self.another)
        self.assertEqual(self.create().status_code, 404)
        self.client.force_login(self.student)
        for stage in (Application.Status.APPROVED, Application.Status.RETURNED, Application.Status.SUBMITTED):
            self.app.status = stage
            self.app.return_reason = "Уточните описание" if stage == Application.Status.RETURNED else ""
            self.app.save()
            self.assertEqual(self.create().status_code, 409)
        self.assertEqual(Review.objects.count(), 0)
        self.app.status = Application.Status.COMPLETED
        self.app.save()
        response = self.create(actual_pay_rub=0)
        self.assertEqual(response.status_code, 201)
        row = response.json()
        self.assertEqual((row["status"], row["actual_pay_rub"], row["placement_title"]),
                         ("pending", 0, self.app.placement.title))
        self.assertIsNone(row["had_mentor"])
        self.assertEqual(self.create(rating=1).status_code, 409)
        self.assertEqual(Review.objects.get().rating, 4)
        own = self.client.get(reverse("student-reviews"))
        self.assertEqual(own.json(), [row])
        self.assertIn("no-store", own.headers["Cache-Control"])
        self.client.force_login(self.another)
        self.assertEqual(self.client.get(reverse("student-reviews")).json(), [])

    def test_validation_rejects_bad_fields_and_never_partially_saves(self):
        self.client.force_login(self.student)
        for invalid in [{"rating": 0}, {"rating": 6}, {"rating": True}, {"rating": "5"}, {"rating": 3.5},
                        {"tasks": "  "}, {"tasks": 23}, {"tasks": "x"*2001}, {"actual_pay_rub": -1},
                        {"actual_pay_rub": 2**31}, {"had_mentor": "yes"}, {"helped_with_report": 1},
                        {"actual_pay_rub": False}, {"offered_employment": False, "stayed_employed": True},
                        {"status": "published"}, {"return_reason": "пусто"}, {"student": self.student.pk}]:
            with self.subTest(invalid=invalid):
                self.assertEqual(self.create(**invalid).status_code, 400)
        self.assertFalse(Review.objects.exists())
        self.assertEqual(self.create(rating=5, tasks="  Учёт  ", actual_pay_rub=None,
                                     offered_employment=None, stayed_employed=True).json()["tasks"], "Учёт")

    def test_role_boundaries_and_csrf(self):
        queue = reverse("curator-reviews")
        private = reverse("student-reviews")
        publish = reverse("review-publish", args=[1])
        self.assertEqual(self.client.get(private).status_code, 403)
        self.assertEqual(self.client.get(queue).status_code, 403)
        self.client.force_login(self.curator)
        self.assertEqual(self.create().status_code, 403)
        self.assertEqual(self.client.get(private).status_code, 403)
        self.assertEqual(self.client.get(queue, {"status": "missing"}).status_code, 400)
        self.assertEqual(self.client.get(queue, {"status": "pending"}).json(), [])
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(queue).status_code, 403)
        self.assertEqual(self.post(publish, {}).status_code, 403)
        self.client = Client(enforce_csrf_checks=True)
        self.client.force_login(self.student)
        self.assertEqual(self.create().status_code, 403)
        token = self.client.get(reverse("auth-csrf")).json()["csrf_token"]
        r = self.client.post(private, {"application": self.app.pk, "rating": 4, "tasks": "Конспект"},
                             content_type="application/json", headers={"X-CSRFToken": token})
        self.assertEqual(r.status_code, 201)
        self.client.force_login(self.curator)
        self.assertEqual(self.post(reverse("review-publish", args=[r.json()["id"]]), {}).status_code, 403)

    def test_moderation_return_correction_publication(self):
        self.client.force_login(self.student)
        row = self.create().json()
        pk = row["id"]
        ret, publish, correct = [reverse(n, args=[pk]) for n in ("review-return", "review-publish", "review-resubmit")]
        public = reverse("placement-reviews", args=[1])
        stats = reverse("placement-stats", args=[1])
        edited = {"rating": 5, "tasks": "Анализировала почвенные пробы", "actual_pay_rub": 12000}
        self.assertEqual(self.client.get(public).json(), [])
        self.assertEqual(self.client.get(stats).json()["review_count"], 0)
        self.assertEqual(self.post(correct, edited).status_code, 409)
        self.client.force_login(self.curator)
        self.assertEqual(self.client.get(reverse("curator-reviews"), {"status": "pending"}).json(), [row])
        self.assertEqual(self.post(ret, {"reason": "  "}).status_code, 400)
        self.assertEqual(self.post(ret, {"reason": "x"*1001}).status_code, 400)
        self.assertEqual(self.post(publish, {"rating": 5}).status_code, 400)
        back = self.post(ret, {"reason": "Уточните выполненные задачи"}).json()
        self.assertEqual(back["status"], "returned")
        self.assertEqual(self.post(publish, {}).status_code, 409)
        self.assertEqual(self.client.get(public).json(), [])
        self.assertEqual(self.client.get(stats).json()["review_count"], 0)
        self.client.force_login(self.another)
        self.assertEqual(self.post(correct, edited).status_code, 404)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse("student-reviews")).json()[0]["return_reason"], back["return_reason"])
        self.assertEqual(self.post(correct, {"rating": row["rating"], "tasks": row["tasks"]}).status_code, 400)
        fixed = self.post(correct, edited).json()
        self.assertEqual((fixed["id"], fixed["status"], fixed["return_reason"]), (pk, "pending", ""))
        self.client.force_login(self.curator)
        self.assertEqual(self.post(publish, {}).json()["status"], "published")
        self.assertEqual(self.post(publish, {}).status_code, 409)
        self.assertEqual(self.post(ret, {"reason": "После публикации"}).status_code, 409)
        self.client.logout()
        self.assertEqual(self.client.get(public).json(), [{"rating": 5, "tasks": edited["tasks"]}])
        self.assertEqual(self.client.get(stats).json()["average_pay_rub"], 12000)
        self.client.force_login(self.student)
        self.assertEqual(self.post(correct, edited).status_code, 409)
        self.assertEqual(self.create().status_code, 409)

    def test_denominators_publication_and_placement_boundaries(self):
        def add(username, placement, rating, pay, mentor, *, stage="published"):
            user = get_user_model().objects.create_user(username=username)
            app = Application.objects.create(student=user, placement_id=placement, status="completed", motivation="Учёт")
            return Review.objects.create(application=app, rating=rating, tasks="Учёт", status=stage,
                                         actual_pay_rub=pay, had_mentor=mentor,
                                         return_reason="Уточните описание" if stage == "returned" else "")

        for scope in ("placement", "organization"):
            self.assertEqual(self.client.get(reverse(f"{scope}-stats", args=[999])).status_code, 404)
            self.assertEqual(self.client.get(reverse(f"{scope}-reviews", args=[999])).status_code, 404)
            empty = self.client.get(reverse(f"{scope}-stats", args=[1])).json()
            self.assertEqual(empty["review_count"], 0)
            self.assertIsNone(empty["average_rating"])
            self.assertIsNone(empty["average_pay_rub"])
            self.assertIsNone(empty["had_mentor"]["percent"])
        add("unpaid", 1, 5, 0, False)
        add("unknown", 1, 3, None, None)
        add("paid", 1, 4, 24000, True)
        add("pending", 1, 1, 90000, True, stage="pending")
        add("returned", 1, 1, 91000, True, stage="returned")
        add("other_department_same_org", 3, 5, None, True)
        add("other_org", 2, 1, 55000, False)
        placement = self.client.get(reverse("placement-stats", args=[1])).json()
        self.assertEqual((placement["review_count"], placement["average_rating"], placement["average_pay_rub"],
                          placement["pay_answer_count"]), (3, 4, 12000, 2))
        self.assertEqual(placement["had_mentor"], {"yes": 1, "answered": 2, "percent": 50.0})
        self.assertEqual(placement["stayed_employed"], {"yes": 0, "answered": 0, "percent": None})
        organization = self.client.get(reverse("organization-stats", args=[1])).json()
        self.assertEqual((organization["review_count"], organization["average_rating"], organization["had_mentor"]),
                         (4, 4.25, {"yes": 2, "answered": 3, "percent": 66.7}))
        self.assertEqual(len(self.client.get(reverse("organization-reviews", args=[1])).json()), 4)
        self.assertEqual(len(self.client.get(reverse("placement-reviews", args=[1])).json()), 3)
