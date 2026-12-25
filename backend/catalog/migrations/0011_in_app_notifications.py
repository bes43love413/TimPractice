from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0010_application_history"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Notification",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("kind", models.CharField(max_length=32, choices=[
                    ("status_changed", "Изменение статуса заявки"),
                    ("application_submitted", "Новая заявка"),
                    ("application_resubmitted", "Повторная заявка"),
                ])),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("read_at", models.DateTimeField(blank=True, null=True)),
                ("event", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,
                                            related_name="notifications", to="catalog.applicationstatusevent")),
                ("recipient", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,
                                                related_name="practice_notifications", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["-created_at", "-pk"],
                "constraints": [
                    models.UniqueConstraint(fields=("event", "recipient"), name="unique_notification_event_recipient"),
                    models.CheckConstraint(
                        condition=models.Q(kind__in=["status_changed", "application_submitted", "application_resubmitted"]),
                        name="notification_valid_kind",
                    ),
                ],
                "indexes": [
                    models.Index(fields=["recipient", "read_at"], name="notice_recipient_read_idx"),
                    models.Index(fields=["recipient", "-created_at", "-id"], name="notice_recipient_time_idx"),
                ],
            },
        ),
    ]
