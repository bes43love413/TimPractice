from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class CatalogDetailsMigrationTests(TransactionTestCase):
    before = ("catalog", "0007_merge_catalog_branches")
    after = ("catalog", "0008_catalog_details")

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

    def seed_old(self):
        Org = self.apps.get_model("catalog", "Organization")
        Place = self.apps.get_model("catalog", "Placement")
        Ref = self.apps.get_model("catalog", "PracticeReference")
        User = self.apps.get_model("auth", "User")
        App = self.apps.get_model("catalog", "Application")
        Review = self.apps.get_model("catalog", "Review")
        demo = Org.objects.create(name="Учебная агростанция «Северное поле»", district="D", description="Edited demo")
        real = Org.objects.create(name="КРОК", district="Не указан", description="Existing real")
        unknown = Org.objects.create(name="Legacy organization", district="D", description="Existing unknown")
        demo_place = Place.objects.create(organization=demo, title="Ассистент в агрохимической лаборатории",
                                          direction="Агрономия", min_course=1, work_format="onsite",
                                          skills="Test", stipend_rub=0)
        ref_place = Place.objects.create(organization=real, title="Existing reference title",
                                         direction="IT", skills="Test", min_course=None, work_format=None)
        old_place = Place.objects.create(organization=unknown, title="Existing unclassified place",
                                         direction="IT", min_course=2, work_format="remote", stipend_rub=12000)
        sources = [{"label": "КРОК: стажировки компании", "url": "https://internship.croc.ru/", "date": None}]
        Ref.objects.create(key="croc", placement=ref_place, kind="base", summary="Edited reference", sources=sources)
        user = User.objects.create(username="legacy-student")
        application = App.objects.create(student=user, placement=old_place, status="completed", motivation="Work")
        Review.objects.create(application=application, rating=4, tasks="Existing review", status="published")
        return demo_place.pk, ref_place.pk, old_place.pk, real.pk

    @staticmethod
    def snapshot(apps, field_names=None):
        names = ("Organization", "Placement", "PracticeReference", "Application", "Review")
        result = {}
        for name in names:
            model = apps.get_model("catalog", name)
            names_for_model = field_names[name] if field_names else [f.attname for f in model._meta.concrete_fields]
            result[name] = list(model.objects.order_by("pk").values(*names_for_model))
        return result

    def test_existing_rows_and_source_dates_survive_upgrade_reverse_and_reupgrade(self):
        demo, ref, unknown, real = self.seed_old()
        fields = {name: [f.attname for f in self.apps.get_model("catalog", name)._meta.concrete_fields]
                  for name in ("Organization", "Placement", "PracticeReference", "Application", "Review")}
        original = self.snapshot(self.apps, fields)
        for _ in range(2):
            current = self.migrate(self.after)
            self.assertEqual(self.snapshot(current, fields), original)
            Place = current.get_model("catalog", "Placement")
            Org = current.get_model("catalog", "Organization")
            Ref = current.get_model("catalog", "PracticeReference")
            self.assertEqual(Place.objects.get(pk=demo).admission_status, "open")
            self.assertEqual(Place.objects.get(pk=demo).organization.kind, "demo")
            self.assertEqual(Org.objects.get(pk=real).kind, "real")
            self.assertEqual(Org.objects.get(pk=real).website, "https://internship.croc.ru/")
            self.assertIsNone(Org.objects.get(pk=real).info_checked_on)
            self.assertEqual(Place.objects.get(pk=ref).admission_status, "unknown")
            self.assertIsNone(Ref.objects.get(pk="croc").checked_on)
            self.assertEqual(Place.objects.get(pk=unknown).organization.kind, "unknown")
            self.assertEqual(Place.objects.get(pk=unknown).admission_status, "unknown")
            self.assertIsNone(Place.objects.get(pk=unknown).admission_checked_on)
            reversed_apps = self.migrate(self.before)
            self.assertEqual(self.snapshot(reversed_apps, fields), original)
        connection.check_constraints()
