from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class ApplicationHistoryMigrationTests(TransactionTestCase):
    before = [("catalog","0009_student_profile_favorites")]
    after = [("catalog","0010_application_history")]

    def project(self,target):
        executor=MigrationExecutor(connection)
        executor.migrate(target)
        return executor.loader.project_state(target).apps

    def test_prior_rows_preserved_and_no_invented_history(self):
        self.addCleanup(self.project,self.after)
        apps=self.project(self.before)
        student=apps.get_model("auth","User").objects.create(username="prehistory")
        org=apps.get_model("catalog","Organization").objects.create(name="Legacy",district="R",description="Test",kind="demo")
        place=apps.get_model("catalog","Placement").objects.create(organization=org,title="Legacy",direction="IT",
            min_course=1,work_format="remote",skills="SQL",admission_status="open")
        row=apps.get_model("catalog","Application").objects.create(student_id=student.pk,placement_id=place.pk,
            motivation="Existing",status="returned",return_reason="Actual existing reason")
        profile=apps.get_model("catalog","StudentProfile").objects.create(student_id=student.pk,course=2)
        favorite=apps.get_model("catalog","FavoritePlacement").objects.create(student_id=student.pk,placement_id=place.pk)
        entities=[("auth","User",student.pk),("catalog","Organization",org.pk),("catalog","Placement",place.pk),
                  ("catalog","Application",row.pk),("catalog","StudentProfile",profile.pk),("catalog","FavoritePlacement",favorite.pk)]
        def snapshot(registry):
            return [registry.get_model(app,model).objects.filter(pk=pk).values().get() for app,model,pk in entities]
        expected=snapshot(apps)
        apps=self.project(self.after)
        self.assertEqual(snapshot(apps),expected)
        Event=apps.get_model("catalog","ApplicationStatusEvent")
        self.assertFalse(Event.objects.exists())
        Event.objects.create(application_id=row.pk,actor_id=student.pk,previous_status="returned",
                             new_status="submitted",motivation="Updated",previous_motivation="Existing",
                             previous_return_reason="Actual existing reason")
        apps=self.project(self.before)
        self.assertEqual(snapshot(apps),expected)
        apps=self.project(self.after)
        self.assertEqual(snapshot(apps),expected)
        self.assertFalse(apps.get_model("catalog","ApplicationStatusEvent").objects.exists())
