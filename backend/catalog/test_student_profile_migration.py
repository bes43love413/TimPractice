from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class StudentProfileMigrationTests(TransactionTestCase):
    old = [("catalog", "0008_catalog_details")]
    new = [("catalog", "0009_student_profile_favorites")]

    def project(self, target):
        executor = MigrationExecutor(connection)
        executor.migrate(target)
        return executor.loader.project_state(target).apps

    def test_existing_rows_survive_upgrade_rollback_and_reupgrade(self):
        self.addCleanup(self.project, self.new)
        apps = self.project(self.old)
        student = apps.get_model("auth","User").objects.create(username="migration-student")
        org = apps.get_model("catalog","Organization").objects.create(
            name="Migration organization",district="D",description="Test",kind="demo")
        place = apps.get_model("catalog","Placement").objects.create(
            organization=org,title="Migration place",direction="IT",
            min_course=1,work_format="remote",skills="SQL",stipend_rub=0,admission_status="open")
        application = apps.get_model("catalog","Application").objects.create(
            student_id=student.pk,placement_id=place.pk,motivation="Preserve me",status="completed")
        review = apps.get_model("catalog","Review").objects.create(
            application_id=application.pk,rating=4,tasks="Existing tasks",actual_pay_rub=0,status="published")
        rows = [("auth","User",student.pk),("catalog","Organization",org.pk),
                ("catalog","Placement",place.pk),("catalog","Application",application.pk),("catalog","Review",review.pk)]
        def snapshot(registry):
            return [registry.get_model(app,model).objects.filter(pk=pk).values().get()
                    for app,model,pk in rows]
        expected = snapshot(apps)
        apps = self.project(self.new)
        self.assertEqual(snapshot(apps),expected)
        apps.get_model("catalog","StudentProfile").objects.create(student_id=student.pk,course=2,min_stipend_rub=0)
        apps.get_model("catalog","FavoritePlacement").objects.create(student_id=student.pk,placement_id=place.pk)
        apps = self.project(self.old)
        self.assertEqual(snapshot(apps),expected)
        apps = self.project(self.new)
        self.assertEqual(snapshot(apps),expected)
        self.assertFalse(apps.get_model("catalog","StudentProfile").objects.exists())
        self.assertFalse(apps.get_model("catalog","FavoritePlacement").objects.exists())
