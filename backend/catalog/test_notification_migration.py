from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class NotificationMigrationTests(TransactionTestCase):
    before = ("catalog", "0010_application_history")
    after = ("catalog", "0011_in_app_notifications")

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

    def snapshot(self, apps):
        return {name: list(apps.get_model("catalog", name).objects.order_by("pk").values())
                for name in ("Organization", "Placement", "Application", "ApplicationStatusEvent")}

    def test_upgrade_rollback_and_reupgrade_preserve_existing_application_history(self):
        Org = self.apps.get_model("catalog", "Organization")
        Place = self.apps.get_model("catalog", "Placement")
        User = self.apps.get_model("auth", "User")
        App = self.apps.get_model("catalog", "Application")
        Event = self.apps.get_model("catalog", "ApplicationStatusEvent")
        org = Org.objects.create(name="Legacy organization", district="D", description="Legacy")
        place = Place.objects.create(organization=org, title="Legacy place", direction="IT", skills="SQL")
        student = User.objects.create(username="legacy-student")
        curator = User.objects.create(username="legacy-curator")
        application = App.objects.create(student=student, placement=place, status="submitted", motivation="Work")
        event = Event.objects.create(application=application, actor=student, previous_status="",
                                     new_status="submitted", motivation="Work", occurred_at=application.created_at)
        original = self.snapshot(self.apps)
        current = self.migrate(self.after)
        self.assertEqual(self.snapshot(current), original)
        Notice = current.get_model("catalog", "Notification")
        self.assertFalse(Notice.objects.exists())  # Existing history is not sent again.
        Notice.objects.create(event_id=event.pk, recipient_id=curator.pk, kind="application_submitted")
        rolled_back = self.migrate(self.before)
        self.assertEqual(self.snapshot(rolled_back), original)
        current = self.migrate(self.after)
        self.assertEqual(self.snapshot(current), original)
        self.assertFalse(current.get_model("catalog", "Notification").objects.exists())
        connection.check_constraints()
