from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class DomainIntegrityMigrationTests(TransactionTestCase):
    before = ("catalog", "0005_review_return_reason")
    after = ("catalog", "0006_domain_integrity")

    def migrate(self, target):
        executor = MigrationExecutor(connection)
        executor.migrate([target])
        return executor.loader.project_state([target]).apps

    def setUp(self):
        super().setUp()
        self.apps = self.migrate(self.before)
        self.addCleanup(self.restore_schema)

    def restore_schema(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())

    def seed_old_schema(self):
        User = self.apps.get_model("auth", "User")
        Organization = self.apps.get_model("catalog", "Organization")
        Placement = self.apps.get_model("catalog", "Placement")
        Application = self.apps.get_model("catalog", "Application")
        Review = self.apps.get_model("catalog", "Review")
        org = Organization.objects.create(name="Legacy organization", district="D", description="Legacy")
        place = Placement.objects.create(
            organization=org, title="Legacy place", direction="Agronomy", min_course=1,
            work_format="hybrid", skills="SQL", stipend_rub=0)
        first = User.objects.create(username="legacy_a")
        second = User.objects.create(username="legacy_b")
        app = Application.objects.create(student=first, placement=place, status="completed", motivation="Work")
        returned = Application.objects.create(
            student=second, placement=place, status="returned", motivation="Plan", return_reason="Clarify")
        review = Review.objects.create(
            application=app, rating=5, tasks="Task description", status="returned",
            return_reason="Review remark", offered_employment=None, stayed_employed=True,
            had_mentor=False, actual_pay_rub=None)
        return returned.pk, review.pk

    @staticmethod
    def snapshot(apps):
        return {
            name: list(apps.get_model("catalog", name).objects.order_by("pk").values())
            for name in ("Organization", "Placement", "Application", "Review")
        }

    def test_existing_rows_survive_upgrade_and_reverse(self):
        self.seed_old_schema()
        expected = self.snapshot(self.apps)
        current = self.migrate(self.after)
        self.assertEqual(self.snapshot(current), expected)
        reversed_apps = self.migrate(self.before)
        self.assertEqual(self.snapshot(reversed_apps), expected)
        self.assertEqual(self.snapshot(self.migrate(self.after)), expected)
        connection.check_constraints()

    def test_invalid_legacy_rows_are_reported_without_rewriting(self):
        returned_id, review_id = self.seed_old_schema()
        Application = self.apps.get_model("catalog", "Application")
        Review = self.apps.get_model("catalog", "Review")
        Application.objects.filter(pk=returned_id).update(return_reason="\t\u00a0")
        Review.objects.filter(pk=review_id).update(offered_employment=False)
        expected = self.snapshot(self.apps)
        try:
            with self.assertRaises(RuntimeError) as caught:
                self.migrate(self.after)
            self.assertIn("Application: inconsistent return_reason", str(caught.exception))
            self.assertIn("Review: inconsistent employment answers", str(caught.exception))
            self.assertEqual(self.snapshot(self.apps), expected)
            self.assertNotIn(self.after, MigrationExecutor(connection).loader.applied_migrations)
        finally:
            # Correct synthetic test rows so cleanup can restore the schema.
            Application.objects.filter(pk=returned_id).update(return_reason="Clarify")
            Review.objects.filter(pk=review_id).update(offered_employment=None)
