"""Idempotently create explicitly synthetic TimPractice demo records."""
import json
import secrets
from collections import Counter
from pathlib import Path

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from catalog.models import Application, Organization, Placement, Review
from catalog.roles import CURATOR, ROLE_GROUPS, STUDENT


CATALOG = Path(__file__).resolve().parents[2] / "fixtures" / "demo_catalog.json"
DEMO_ACCOUNTS = (
    ("demo_student", False, STUDENT),
    ("demo_curator", True, CURATOR),
)
HISTORY_USERNAME = "demo_history_student"
HISTORY_MARKER = {"first_name": "Учебный", "last_name": "Пример"}
HISTORY_PLACE = ("Учебный кооператив «Луговая долина»", "Практикант в группе агроданных")


class SeedReport:
    def __init__(self):
        self.counts = {label: Counter() for label in (
            "Организации", "Места практики", "Учётные записи", "Заявки", "Отзывы")}
        self.passwords = []
        self.warnings = []

    def record(self, category, state):
        self.counts[category][state] += 1

    def skip(self, category, message):
        self.record(category, "skipped")
        self.warnings.append(message)


def ensure_record(model, identity, defaults, report, category, label):
    """Reuse an identical record, but never overwrite an occupied natural key."""
    row, created = model.objects.get_or_create(**identity, defaults=defaults)
    if created:
        report.record(category, "created")
        return row
    if all(getattr(row, field) == value for field, value in defaults.items()):
        report.record(category, "existing")
        return row
    report.skip(category, f"{label}: существующие данные отличаются, оставлены без изменений.")
    return None


def seed_catalog(report):
    # The fixture remains the single source of synthetic catalog content.
    # Its IDs are used only to associate fixture descriptions with each other,
    # never as primary keys when creating records in an existing database.
    try:
        rows = json.loads(CATALOG.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CommandError("Не удалось прочитать учебный каталог.") from exc

    organizations = {}
    places = {}
    for item in rows:
        if item["model"] != "catalog.organization":
            continue
        fields = dict(item["fields"])
        name = fields.pop("name")
        organizations[item["pk"]] = ensure_record(
            Organization, {"name": name}, fields, report, "Организации", name)

    for item in rows:
        if item["model"] != "catalog.placement":
            continue
        fields = dict(item["fields"])
        organization = organizations[fields.pop("organization")]
        title = fields.pop("title")
        if organization is None:
            report.skip("Места практики", f"{title}: организация отличается от учебного примера; пропуск.")
            continue
        place = ensure_record(
            Placement, {"organization": organization, "title": title}, fields,
            report, "Места практики", title)
        if place is not None:
            places[(organization.name, title)] = place
    return places


def ensure_account(report, username, staff, role, marker=None):
    """Only new accounts receive a password and roles. Existing accounts are read-only."""
    User = get_user_model()
    group = Group.objects.get(name=ROLE_GROUPS[role])
    permissions = set(Permission.objects.filter(
        content_type__app_label="catalog", content_type__model__in=["organization", "placement"]
    ).values_list("pk", flat=True)) if staff else set()

    # These groups normally carry no Django permissions; do not attach a new
    # demo account to a group that has acquired unrelated permissions.
    if not set(group.permissions.values_list("pk", flat=True)) <= permissions:
        report.skip("Учётные записи", f"{username}: в группе есть дополнительные права; пропуск.")
        return None

    user = User.objects.filter(username=username).first()
    if user is None:
        password = secrets.token_urlsafe(16)
        user, created = User.objects.get_or_create(
            username=username, defaults={
                "password": make_password(password), "is_active": True,
                "is_staff": staff, "is_superuser": False, **(marker or {}),
            })
        if created:
            user.groups.add(group)
            user.user_permissions.set(permissions)
            report.record("Учётные записи", "created")
            report.passwords.append((username, password))
            return user

    # In particular, never promote a preexisting ordinary/staff account into
    # a student or curator by matching a reserved demo username.
    if (
        user.is_active and user.is_staff == staff and not user.is_superuser
        and set(user.groups.values_list("pk", flat=True)) == {group.pk}
        and set(user.user_permissions.values_list("pk", flat=True)) == permissions
        and all(getattr(user, field) == value for field, value in (marker or {}).items())
    ):
        report.record("Учётные записи", "existing")
        return user

    report.skip(
        "Учётные записи",
        f"{username}: существующая учётная запись не соответствует учебному профилю; роль и пароль не изменены.")
    return None


def seed_history(report, places):
    place = places.get(HISTORY_PLACE)
    # A reference card (when the optional partner catalog is installed) is
    # not an actual available placement and must not receive synthetic reviews.
    if place is None or hasattr(place, "reference"):
        report.skip("Заявки", "Учебное место для примера изменено или недоступно; история не добавлена.")
        report.skip("Отзывы", "Нет подходящего учебного места; пропуск примера.")
        return
    student = ensure_account(report, HISTORY_USERNAME, False, STUDENT, HISTORY_MARKER)
    if student is None:
        report.skip("Заявки", "Нет подходящей учебной учётной записи; пропуск примера.")
        report.skip("Отзывы", "Нет подходящей учебной учётной записи; пропуск примера.")
        return

    application = ensure_record(
        Application, {"student": student, "placement": place},
        {"status": Application.Status.COMPLETED, "return_reason": "",
         "motivation": "Учебный пример: обработка демонстрационных данных хозяйства."},
        report, "Заявки", "Учебная завершённая заявка")
    if application is None:
        report.skip("Отзывы", "Учебная заявка уже изменена; отзыв не добавлен.")
        return

    ensure_record(
        Review, {"application": application},
        {"rating": 4, "tasks": "Учебный пример отзыва: работа с условными таблицами и проверка данных.",
         "had_mentor": True, "helped_with_report": None, "offered_employment": None,
         "stayed_employed": None, "actual_pay_rub": None,
         "status": Review.Status.PUBLISHED, "return_reason": ""},
        report, "Отзывы", "Учебный пример опубликованного отзыва")


class Command(BaseCommand):
    help = "Идемпотентно заполнить учебный каталог и создать отдельные демонстрационные аккаунты."

    def add_arguments(self, parser):
        parser.add_argument("--with-history", action="store_true",
                            help="Добавить отдельного учебного студента, завершённую заявку и пример опубликованного отзыва.")

    def handle(self, *args, **options):
        report = SeedReport()
        # Output (including one-time passwords) only after all writes succeed.
        with transaction.atomic():
            places = seed_catalog(report)
            for username, staff, role in DEMO_ACCOUNTS:
                ensure_account(report, username, staff, role)
            if options["with_history"]:
                seed_history(report, places)

        for category, counts in report.counts.items():
            self.stdout.write(f"{category}: создано {counts['created']}, уже есть {counts['existing']}, "
                              f"пропущено {counts['skipped']}.")
        for username, password in report.passwords:
            self.stdout.write(f"Локальный демо-пользователь {username}. Начальный пароль: {password}")
        for warning in report.warnings:
            self.stderr.write(warning)
