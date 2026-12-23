from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("catalog", "0002_practice_role_groups")]

    operations = [
        migrations.AddField(
            model_name="application", name="motivation",
            field=models.CharField("Интересующие задачи", max_length=1000, default=""),
            preserve_default=False,
        ),
        migrations.AddConstraint(
            model_name="application",
            constraint=models.UniqueConstraint(fields=("student", "placement"),
                                               name="unique_application_student_placement"),
        ),
    ]
