"""Check fresh installation and upgrades on throwaway SQLite databases."""
import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path


LEGACY = ("catalog", "0007_merge_catalog_branches")
# These fields existed before the catalog detail migration and carry user data.
PRESERVED_FIELDS = {
    ("auth", "User"): ("id", "username", "password", "is_staff", "is_superuser"),
    ("catalog", "Organization"): ("id", "name", "district", "description"),
    ("catalog", "Placement"): ("id", "organization_id", "title", "direction",
                               "min_course", "work_format", "skills", "stipend_rub"),
    ("catalog", "PracticeReference"): ("key", "placement_id", "kind", "summary", "sources"),
    ("catalog", "Application"): ("id", "student_id", "placement_id", "motivation",
                                 "status", "return_reason", "created_at"),
    ("catalog", "Review"): ("id", "application_id", "rating", "tasks", "status",
                            "return_reason", "had_mentor", "actual_pay_rub"),
}


def seed_legacy(apps):
    user = apps.get_model("auth", "User").objects.create(
        username="migration-check-user", password="!", is_staff=False, is_superuser=False,
    )
    org = apps.get_model("catalog", "Organization").objects.create(
        name="Migration check organization", district="Test district", description="Existing demo record",
    )
    Place = apps.get_model("catalog", "Placement")
    place = Place.objects.create(
        organization=org, title="Migration check placement", direction="Agronomy",
        min_course=3, work_format="hybrid", skills="SQL", stipend_rub=0,
    )
    reference_place = Place.objects.create(
        organization=org, title="Migration check reference", direction="Agronomy",
        min_course=None, work_format=None, skills="Excel", stipend_rub=None,
    )
    apps.get_model("catalog", "PracticeReference").objects.create(
        key="migration-check-reference", placement=reference_place, kind="base", summary="Existing source",
        sources=[{"label": "Example source", "url": "https://example.invalid/", "date": None}],
    )
    Application = apps.get_model("catalog", "Application")
    completed = Application.objects.create(
        student=user, placement=place, status="completed", motivation="Existing application",
    )
    Application.objects.create(
        student=user, placement=reference_place, status="returned", motivation="Existing draft",
        return_reason="Clarify dates",
    )
    apps.get_model("catalog", "Review").objects.create(
        application=completed, rating=4, tasks="Existing review", status="published",
        had_mentor=True, actual_pay_rub=0,
    )


def snapshot(apps):
    return {
        label: list(apps.get_model(*label).objects.order_by("pk").values(*fields))
        for label, fields in PRESERVED_FIELDS.items()
    }


def check_database(scenario):
    # Do not import settings from a caller-selected deployment or use a saved key.
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
    os.environ["SECRET_KEY"] = secrets.token_urlsafe(64)
    os.environ["DEBUG"] = "false"
    from django.conf import settings

    with tempfile.TemporaryDirectory(prefix="timpractice-migrations-") as directory:
        # Set the database path before Django creates any connections.
        path = Path(directory) / "check.sqlite3"
        settings.DATABASES = {
            "default": {"ENGINE": "django.db.backends.sqlite3", "NAME": path}
        }
        import django
        django.setup()
        from django.core.management import call_command
        from django.db import connection, connections
        from django.db.migrations.executor import MigrationExecutor

        try:
            expected = None
            if scenario == "upgrade":
                executor = MigrationExecutor(connection)
                targets = [LEGACY, *(
                    node for node in executor.loader.graph.leaf_nodes() if node[0] != "catalog"
                )]
                executor.migrate(targets)
                old_apps = executor.loader.project_state(targets).apps
                seed_legacy(old_apps)
                expected = snapshot(old_apps)

            call_command("migrate", interactive=False, verbosity=0)
            executor = MigrationExecutor(connection)
            leaves = executor.loader.graph.leaf_nodes()
            if executor.migration_plan(leaves):
                raise RuntimeError("Not all migrations have been applied")
            connection.check_constraints()
            if expected is not None:
                actual = snapshot(executor.loader.project_state(leaves).apps)
                for label in expected:
                    if actual[label] != expected[label]:
                        raise RuntimeError(f"Existing data changed after migration: {label}")
            print(f"{scenario}: OK (all migrations applied, SQLite foreign keys checked"
                  + (", existing records preserved)" if expected is not None else ")"))
        finally:
            connections.close_all()


if __name__ == "__main__":
    # Separate processes keep the two databases and Django connections isolated.
    if len(sys.argv) == 1:
        for scenario in ("fresh", "upgrade"):
            subprocess.run([sys.executable, __file__, scenario], check=True)
    elif len(sys.argv) == 2 and sys.argv[1] in {"fresh", "upgrade"}:
        check_database(sys.argv[1])
    else:
        raise SystemExit("Usage: python backend/check_migrations.py [fresh|upgrade]")
