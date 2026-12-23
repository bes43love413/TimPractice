from django.db import migrations


def add_role_groups(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    for name in ("timpractice_student", "timpractice_curator"):
        Group.objects.using(schema_editor.connection.alias).get_or_create(name=name)


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0001_initial"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]
    # Retain groups and user memberships on rollback.
    operations = [migrations.RunPython(add_role_groups, migrations.RunPython.noop)]
