from io import StringIO

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse

from .management.commands.seed_demo import HISTORY_PLACE, HISTORY_USERNAME
from .models import Application, Organization, Placement, Review
from .roles import CURATOR, ROLE_GROUPS, STUDENT, domain_role


class SeedDemoTests(TestCase):
    def run_seed(self, with_history=False):
        out, err = StringIO(), StringIO()
        call_command("seed_demo", with_history=with_history, stdout=out, stderr=err)
        passwords = {}
        for line in out.getvalue().splitlines():
            if ". Начальный пароль: " in line:
                label, password = line.split(". Начальный пароль: ", 1)
                passwords[label.split()[-1]] = password
        return out.getvalue(), err.getvalue(), passwords

    @staticmethod
    def snapshot():
        return {
            model.__name__: list(model.objects.order_by("pk").values())
            for model in (Organization, Placement, Application, Review, get_user_model())
        }

    def test_clean_seed_repeat_and_authentication(self):
        out, err, passwords = self.run_seed()
        self.assertEqual(err, "")
        self.assertEqual(set(passwords), {"demo_student", "demo_curator"})
        self.assertNotEqual(passwords["demo_student"], passwords["demo_curator"])
        self.assertEqual((Organization.objects.count(), Placement.objects.count(),
                          get_user_model().objects.count(), Application.objects.count(), Review.objects.count()),
                         (2, 3, 2, 0, 0))
        self.assertIn("Организации: создано 2, уже есть 0, пропущено 0.", out)
        self.assertIn("Места практики: создано 3, уже есть 0, пропущено 0.", out)
        student = authenticate(username="demo_student", password=passwords["demo_student"])
        curator = authenticate(username="demo_curator", password=passwords["demo_curator"])
        self.assertEqual(domain_role(student), STUDENT)
        self.assertEqual(domain_role(curator), CURATOR)
        self.assertFalse(student.is_staff)
        self.assertFalse(student.has_perm("catalog.change_placement"))
        self.assertTrue(curator.is_staff)
        self.assertFalse(curator.is_superuser)
        self.assertTrue(curator.has_perm("catalog.change_placement"))
        self.assertFalse(curator.has_perm("catalog.change_application"))
        before = self.snapshot()
        out, err, new_passwords = self.run_seed()
        self.assertEqual(err, "")
        self.assertEqual(new_passwords, {})
        self.assertIn("Организации: создано 0, уже есть 2, пропущено 0.", out)
        self.assertIn("Места практики: создано 0, уже есть 3, пропущено 0.", out)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.client.get(reverse("placement-list")).status_code, 200)
        self.assertEqual(len(self.client.get(reverse("placement-list")).json()), 3)
        self.assertEqual(self.client.get(reverse("placement-detail", args=[1])).json()["stipend_rub"], None)
        self.assertEqual(self.client.get(reverse("placement-detail", args=[3])).json()["stipend_rub"], 0)

    def test_unrelated_rows_and_existing_primary_keys_are_never_overwritten(self):
        user = get_user_model().objects.create_user(username="ordinary", password="old-local-password")
        org = Organization.objects.create(pk=1, name="Existing org", district="D", description="Do not change")
        place = Placement.objects.create(pk=1, organization=org, title="Existing place", direction="IT",
                                         min_course=3, work_format="remote", skills="SQL", stipend_rub=55000)
        app = Application.objects.create(student=user, placement=place, status="completed", motivation="Work")
        review = Review.objects.create(application=app, rating=5, tasks="Existing review", status="published")
        expected = self.snapshot()
        self.run_seed()
        self.run_seed(with_history=True)
        for model, row in ((Organization, org), (Placement, place), (Application, app),
                           (Review, review), (get_user_model(), user)):
            current = model.objects.filter(pk=row.pk).values().get()
            self.assertEqual(current, expected[model.__name__][0])
        self.assertEqual(Organization.objects.count(), 3)
        self.assertEqual(Placement.objects.count(), 4)
        self.assertEqual(Application.objects.count(), 2)
        self.assertEqual(Review.objects.count(), 2)
        self.assertEqual(Review.objects.filter(application__placement__organization=org).count(), 1)

    def test_existing_fixture_and_edited_row_are_preserved(self):
        call_command("loaddata", "demo_catalog", verbosity=0)
        changed = Placement.objects.get(pk=2)
        Placement.objects.filter(pk=changed.pk).update(stipend_rub=12345, skills="Edited by owner")
        ordinary_snapshot = list(Placement.objects.order_by("pk").values())
        _, warnings, _ = self.run_seed(with_history=True)
        self.assertIn("существующие данные отличаются", warnings)
        self.assertIn("история не добавлена", warnings)
        self.assertEqual(list(Placement.objects.order_by("pk").values()), ordinary_snapshot)
        self.assertEqual(Organization.objects.count(), 2)
        self.assertEqual(Placement.objects.count(), 3)
        self.assertEqual(Review.objects.count(), 0)
        self.assertFalse(get_user_model().objects.filter(username=HISTORY_USERNAME).exists())

    def test_organization_collision_skips_linked_synthetic_places(self):
        org = Organization.objects.create(name=HISTORY_PLACE[0], district="Existing district",
                                          description="Existing organization")
        expected = Organization.objects.filter(pk=org.pk).values().get()
        _, warnings, _ = self.run_seed(with_history=True)
        self.assertIn("организация отличается", warnings)
        self.assertEqual(Organization.objects.filter(pk=org.pk).values().get(), expected)
        self.assertEqual(org.placements.count(), 0)
        self.assertEqual(Placement.objects.count(), 2)
        self.assertFalse(Review.objects.exists())

    def test_colliding_accounts_are_not_promoted_or_recredentialed(self):
        User = get_user_model()
        student = User.objects.create_user(username="demo_student", password="original-student")
        curator = User.objects.create_user(username="demo_curator", password="original-curator", is_staff=True)
        history = User.objects.create_user(username=HISTORY_USERNAME, password="original-history")
        student_group = Group.objects.get(name=ROLE_GROUPS[STUDENT])
        curator.groups.add(student_group)
        history.groups.add(student_group)
        before = self.snapshot()[User.__name__]
        _, warnings, passwords = self.run_seed(with_history=True)
        self.assertEqual(passwords, {})
        self.assertIn("роль и пароль не изменены", warnings)
        self.assertEqual(self.snapshot()[User.__name__], before)
        self.assertFalse(student.groups.exists())
        self.assertEqual(list(curator.groups.values_list("name", flat=True)), [ROLE_GROUPS[STUDENT]])
        self.assertEqual(list(history.groups.values_list("name", flat=True)), [ROLE_GROUPS[STUDENT]])
        self.assertFalse(Application.objects.exists())
        self.assertFalse(Review.objects.exists())

    def test_seed_does_not_grant_unrelated_group_permissions(self):
        group = Group.objects.get(name=ROLE_GROUPS[STUDENT])
        permission = Permission.objects.get(content_type__app_label="auth", codename="change_user")
        group.permissions.add(permission)
        _, warnings, passwords = self.run_seed(with_history=True)
        self.assertEqual(set(passwords), {"demo_curator"})
        self.assertIn("дополнительные права", warnings)
        self.assertFalse(get_user_model().objects.filter(username__in=["demo_student", HISTORY_USERNAME]).exists())
        self.assertTrue(group.permissions.filter(pk=permission.pk).exists())
        self.assertFalse(Review.objects.exists())

    def test_optional_history_is_labeled_and_stays_idempotent(self):
        self.run_seed()
        out, err, passwords = self.run_seed(with_history=True)
        self.assertEqual(err, "")
        self.assertEqual(set(passwords), {HISTORY_USERNAME})
        self.assertIn("Заявки: создано 1, уже есть 0, пропущено 0.", out)
        self.assertEqual((Application.objects.count(), Review.objects.count()), (1, 1))
        review = Review.objects.select_related("application__placement__organization", "application__student").get()
        app = review.application
        self.assertEqual(app.student.username, HISTORY_USERNAME)
        self.assertEqual((app.placement.organization.name, app.placement.title), HISTORY_PLACE)
        self.assertEqual((app.status, review.status), ("completed", "published"))
        self.assertTrue(review.tasks.startswith("Учебный пример"))
        self.assertIsNone(review.actual_pay_rub)
        self.assertEqual(len(self.client.get(reverse("placement-reviews", args=[app.placement_id])).json()), 1)
        self.assertEqual(self.client.get(reverse("placement-stats", args=[app.placement_id])).json()["review_count"], 1)
        self.assertEqual(self.client.get(reverse("placement-stats", args=[1])).json()["review_count"], 0)
        before = self.snapshot()
        _, err, passwords = self.run_seed(with_history=True)
        self.assertEqual(err, "")
        self.assertEqual(passwords, {})
        self.assertEqual(self.snapshot(), before)

    def test_modified_history_is_not_reset_or_regenerated(self):
        self.run_seed(with_history=True)
        Review.objects.update(tasks="Edited sample", status="pending", rating=3)
        before = self.snapshot()
        _, err, _ = self.run_seed(with_history=True)
        self.assertIn("существующие данные отличаются", err)
        self.assertEqual(self.snapshot(), before)
        Application.objects.update(motivation="Edited sample application")
        before = self.snapshot()
        self.run_seed(with_history=True)
        self.assertEqual(self.snapshot(), before)

    def test_atomic_seed_rolls_back_if_required_role_is_missing(self):
        Group.objects.get(name=ROLE_GROUPS[CURATOR]).delete()
        out = StringIO()
        with self.assertRaises(Group.DoesNotExist):
            call_command("seed_demo", stdout=out)
        self.assertFalse(Organization.objects.exists())
        self.assertFalse(Placement.objects.exists())
        self.assertFalse(get_user_model().objects.exists())
        self.assertNotIn("Начальный пароль", out.getvalue())

    def test_fresh_demo_accounts_support_full_api_workflow_and_reseed(self):
        _, _, passwords = self.run_seed()
        student, curator = Client(enforce_csrf_checks=True), Client(enforce_csrf_checks=True)

        def post(client, route, payload, *args):
            token = client.get(reverse("auth-csrf")).json()["csrf_token"]
            return client.post(reverse(route, args=args), payload, content_type="application/json",
                               headers={"X-CSRFToken": token})

        for client, username, role in ((student, "demo_student", STUDENT), (curator, "demo_curator", CURATOR)):
            response = post(client, "auth-login", {"username": username, "password": passwords[username]})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["user"]["role"], role)

        app = post(student, "student-applications", {"placement": 1, "motivation": "Work with samples"})
        self.assertEqual(app.status_code, 201)
        pk = app.json()["id"]
        result = post(curator, "application-return", {"reason": "Clarify details"}, pk)
        self.assertEqual(result.status_code, 200)
        result = post(student, "application-resubmit", {"motivation": "Measure soil samples"}, pk)
        self.assertEqual(result.json()["id"], pk)
        self.assertEqual(post(curator, "application-approve", {}, pk).json()["status"], "approved")
        self.assertEqual(post(curator, "application-complete", {}, pk).json()["status"], "completed")
        review = post(student, "student-reviews", {"application": pk, "rating": 5, "tasks": "Sampling"})
        self.assertEqual(review.status_code, 201)
        review_pk = review.json()["id"]
        self.assertEqual(self.client.get(reverse("placement-stats", args=[1])).json()["review_count"], 0)
        self.assertEqual(post(curator, "review-return", {"reason": "Add details"}, review_pk).json()["status"], "returned")
        self.assertEqual(post(student, "review-resubmit",
                              {"rating": 5, "tasks": "Sampling and logging"}, review_pk).json()["id"], review_pk)
        self.assertEqual(post(curator, "review-publish", {}, review_pk).json()["status"], "published")
        self.assertEqual(self.client.get(reverse("placement-stats", args=[1])).json()["review_count"], 1)
        before = self.snapshot()
        self.run_seed()
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.client.get(reverse("placement-reviews", args=[1])).json(),
                         [{"rating": 5, "tasks": "Sampling and logging"}])
