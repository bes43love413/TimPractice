from datetime import date

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, URLValidator
from django.db import models
from django.db.models.lookups import Exact
from django.utils import timezone

from .preferences import validate_labels


validate_web_url = URLValidator(schemes=["http", "https"])


def return_reason_consistent():
    # Match the whitespace accepted by Python str.strip(), using SQL TRIM.
    whitespace = (
        " \t\n\r\v\f\x1c\x1d\x1e\x1f\x85\xa0\u1680"
        "\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a"
        "\u2028\u2029\u202f\u205f\u3000"
    )
    reason = models.Func("return_reason", models.Value(whitespace), function="TRIM")
    return (models.Q(status="returned") & ~models.Q(Exact(reason, models.Value("")))) | (
        ~models.Q(status="returned") & models.Q(return_reason="")
    )


class Organization(models.Model):
    class Kind(models.TextChoices):
        UNKNOWN = "unknown", "Тип не уточнён"
        DEMO = "demo", "Учебная организация"
        REAL = "real", "Реальная организация"

    name = models.CharField("Название", max_length=160, unique=True)
    district = models.CharField("Район / регион", max_length=100)
    description = models.TextField("Описание")
    kind = models.CharField("Тип организации", max_length=10, choices=Kind.choices, default=Kind.UNKNOWN)
    city = models.CharField("Город / населённый пункт по источнику", max_length=120, blank=True)
    website = models.URLField("Официальная страница", max_length=500, blank=True, validators=[validate_web_url])
    info_source = models.URLField("Источник сведений об организации", max_length=500, blank=True,
                                  validators=[validate_web_url])
    info_checked_on = models.DateField("Дата проверки сведений", null=True, blank=True)
    is_published = models.BooleanField("Показывать в каталоге", default=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(kind__in=["unknown", "demo", "real"]),
                                   name="organization_valid_kind"),
        ]

    def clean(self):
        super().clean()
        if self.info_checked_on and (not self.info_source or self.info_checked_on > timezone.localdate()):
            raise ValidationError({"info_checked_on": "Укажите источник и дату уже проведённой проверки."})

    def __str__(self):
        return self.name


class PlacementQuerySet(models.QuerySet):
    def public(self):
        return self.filter(is_published=True, organization__is_published=True)


class Placement(models.Model):
    class Format(models.TextChoices):
        ONSITE = "onsite", "На площадке"
        HYBRID = "hybrid", "Гибридный"
        REMOTE = "remote", "Удалённый"

    class Admission(models.TextChoices):
        UNKNOWN = "unknown", "Приём не подтверждён"
        OPEN = "open", "Приём открыт"
        CLOSED = "closed", "Приём закрыт"

    organization = models.ForeignKey(Organization, related_name="placements", on_delete=models.PROTECT)
    title = models.CharField("Название места", max_length=160)
    direction = models.CharField("Направление", max_length=120)
    min_course = models.PositiveSmallIntegerField("Минимальный курс", null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(6)])
    work_format = models.CharField("Формат", max_length=10, choices=Format.choices, null=True, blank=True)
    skills = models.TextField("Навыки", help_text="Короткий перечень через запятую.")
    requirements = models.TextField("Дополнительные требования к студентам", blank=True)
    stipend_rub = models.PositiveIntegerField("Предлагаемая оплата в месяц, ₽", null=True, blank=True,
                                             help_text="Пусто: сумма неизвестна; 0: место без оплаты.")
    is_published = models.BooleanField("Показывать в каталоге", default=True)
    admission_status = models.CharField("Приём заявок", max_length=10, choices=Admission.choices,
                                        default=Admission.UNKNOWN)
    admission_source = models.URLField("Источник подтверждения приёма", max_length=500, blank=True,
                                      validators=[validate_web_url])
    admission_checked_on = models.DateField("Дата подтверждения приёма", null=True, blank=True)
    admission_valid_until = models.DateField("Приём подтверждён до", null=True, blank=True)

    objects = PlacementQuerySet.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["organization", "title"], name="unique_placement_at_org"),
            models.CheckConstraint(condition=models.Q(min_course__gte=1, min_course__lte=6), name="placement_course_1_to_6"),
            models.CheckConstraint(
                condition=models.Q(work_format__isnull=True) | models.Q(work_format__in=["onsite", "hybrid", "remote"]),
                name="placement_valid_work_format",
            ),
            models.CheckConstraint(condition=models.Q(admission_status__in=["unknown", "open", "closed"]),
                                   name="placement_valid_admission_status"),
            models.CheckConstraint(
                condition=(models.Q(admission_checked_on__isnull=True)
                           | models.Q(admission_valid_until__isnull=True)
                           | models.Q(admission_valid_until__gte=models.F("admission_checked_on"))),
                name="placement_admission_dates_order",
            ),
        ]
        ordering = ["id"]

    @property
    def pay_status(self):
        return "unknown" if self.stipend_rub is None else "unpaid" if self.stipend_rub == 0 else "paid"

    @property
    def card_type(self):
        if getattr(self, "reference", None) is not None:
            return "reference"
        if self.organization.kind == Organization.Kind.DEMO:
            return "demo"
        if self.organization.kind == Organization.Kind.REAL:
            return "vacancy"
        return "unknown"

    @property
    def can_apply(self):
        if (not self.is_published or not self.organization.is_published
                or self.admission_status != self.Admission.OPEN):
            return False
        card_type = self.card_type
        if card_type == "demo":
            return True
        if card_type != "vacancy":
            return False
        today = timezone.localdate()
        if not (self.admission_source and self.admission_checked_on and self.admission_valid_until
                and self.admission_checked_on <= today <= self.admission_valid_until):
            return False
        try:
            validate_web_url(self.admission_source)
        except ValidationError:
            return False
        return True

    @property
    def admission_label(self):
        if self.card_type == "reference":
            return "Справочная карточка: открытый набор не подтверждён"
        if self.can_apply:
            return "Учебный приём открыт" if self.card_type == "demo" else "Приём подтверждён"
        if self.admission_status == self.Admission.CLOSED:
            return "Приём закрыт"
        if self.admission_valid_until and self.admission_valid_until < timezone.localdate():
            return "Срок подтверждения приёма истёк"
        return "Приём не подтверждён"

    def clean(self):
        super().clean()
        problems = {}
        if self.admission_checked_on and (not self.admission_source or self.admission_checked_on > timezone.localdate()):
            problems["admission_checked_on"] = "Укажите источник и дату уже проведённой проверки."
        if (self.admission_valid_until and self.admission_checked_on
                and self.admission_valid_until < self.admission_checked_on):
            problems["admission_valid_until"] = "Срок не может быть раньше даты подтверждения."
        if self.admission_status == self.Admission.OPEN and self.organization_id:
            try:
                card_type = self.card_type
            except Organization.DoesNotExist:
                card_type = "unknown"
            if card_type in {"reference", "unknown"}:
                problems["admission_status"] = "Справочные места и места с неизвестным типом не открываются для заявок."
            elif card_type == "vacancy":
                if not self.admission_source:
                    problems["admission_source"] = "Укажите действующий источник открытого набора."
                if not self.admission_checked_on:
                    problems["admission_checked_on"] = "Укажите дату подтверждения."
                if not self.admission_valid_until:
                    problems["admission_valid_until"] = "Укажите подтверждённый срок приёма."
        if problems:
            raise ValidationError(problems)

    def __str__(self):
        return self.title


class PracticeReference(models.Model):
    """Публичный материал о практике; это не объявление о наборе."""
    class Kind(models.TextChoices):
        EXPERIENCE = "experience", "Опыт практики"
        INVITATION = "invitation", "Архивное приглашение"
        BASE = "base", "База практики"

    key = models.SlugField(primary_key=True)
    placement = models.OneToOneField(Placement, related_name="reference", on_delete=models.CASCADE)
    kind = models.CharField(max_length=16, choices=Kind.choices)
    summary = models.TextField()
    sources = models.JSONField(help_text='Список источников: [{"label": "Название", "url": "https://...", "date": null}]. Дата источника YYYY-MM-DD или null.')
    checked_on = models.DateField("Дата проверки справочных сведений", null=True, blank=True)

    def clean(self):
        super().clean()
        if self.checked_on and self.checked_on > timezone.localdate():
            raise ValidationError({"checked_on": "Дата проверки не может быть будущей."})
        if self.placement_id:
            try:
                if self.placement.admission_status == Placement.Admission.OPEN:
                    raise ValidationError({"placement": "Сначала отключите приём: справочная карточка не является вакансией."})
            except Placement.DoesNotExist:
                pass  # The foreign key validator reports a missing placement.
        if not isinstance(self.sources, list) or not self.sources:
            raise ValidationError({"sources": "Укажите хотя бы один источник."})
        for item in self.sources:
            try:
                if not isinstance(item, dict) or not isinstance(item.get("label"), str) or not item["label"].strip():
                    raise ValueError()
                if not isinstance(item.get("url"), str):
                    raise ValueError()
                validate_web_url(item["url"])
                value = item.get("date")
                if value is not None and (not isinstance(value, str) or date.fromisoformat(value).isoformat() != value):
                    raise ValueError()
            except (ValidationError, ValueError):
                raise ValidationError({"sources": "Каждый источник требует названия, HTTP(S)-ссылки и даты YYYY-MM-DD либо null."})

    def __str__(self):
        return self.placement.title


class Application(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Подана"
        RETURNED = "returned", "На доработке"
        APPROVED = "approved", "Согласована"
        COMPLETED = "completed", "Практика подтверждена"

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="practice_applications")
    placement = models.ForeignKey(Placement, on_delete=models.PROTECT, related_name="applications")
    motivation = models.CharField("Интересующие задачи", max_length=1000)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.SUBMITTED)
    return_reason = models.CharField("Причина возврата", max_length=1000, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["student", "placement"], name="unique_application_student_placement"),
            models.CheckConstraint(
                condition=models.Q(status__in=["submitted", "returned", "approved", "completed"]),
                name="application_valid_status",
            ),
            models.CheckConstraint(condition=return_reason_consistent(), name="application_return_reason_consistent"),
        ]

    def __str__(self):
        return f"{self.placement} / {self.get_status_display()}"


class ApplicationStatusEvent(models.Model):
    application = models.ForeignKey(Application, on_delete=models.PROTECT, related_name="status_events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="application_status_events")
    occurred_at = models.DateTimeField(default=timezone.now)
    previous_status = models.CharField(max_length=16, choices=Application.Status.choices, blank=True, default="")
    new_status = models.CharField(max_length=16, choices=Application.Status.choices)
    comment = models.CharField(max_length=1000, blank=True, default="")
    motivation = models.CharField(max_length=1000)
    previous_motivation = models.CharField(max_length=1000, blank=True, default="")
    previous_return_reason = models.CharField(max_length=1000, blank=True, default="")

    class Meta:
        ordering = ["occurred_at", "pk"]
        indexes = [models.Index(fields=["application", "occurred_at", "id"], name="app_event_timeline_idx")]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(previous_status="", new_status="submitted")
                    | models.Q(previous_status="submitted", new_status__in=["returned", "approved"])
                    | models.Q(previous_status="returned", new_status="submitted")
                    | models.Q(previous_status="approved", new_status="completed")
                ),
                name="application_event_valid_transition",
            ),
            models.UniqueConstraint(fields=["application"], condition=models.Q(previous_status=""),
                                    name="application_event_unique_initial"),
        ]


class Review(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "На проверке"
        PUBLISHED = "published", "Опубликован"
        RETURNED = "returned", "На доработке"

    application = models.OneToOneField(Application, on_delete=models.PROTECT, related_name="review")
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    tasks = models.TextField("Чем занимался практикант")
    had_mentor = models.BooleanField(null=True, blank=True)
    helped_with_report = models.BooleanField(null=True, blank=True)
    offered_employment = models.BooleanField(null=True, blank=True, verbose_name="Было предложение трудоустройства")
    stayed_employed = models.BooleanField(null=True, blank=True, verbose_name="Остался работать")
    actual_pay_rub = models.PositiveIntegerField(null=True, blank=True, verbose_name="Фактическая оплата в месяц, ₽")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    return_reason = models.CharField("Причина возврата отзыва", max_length=1000, blank=True, default="")

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(rating__gte=1, rating__lte=5), name="review_rating_1_to_5"),
            models.CheckConstraint(condition=models.Q(status__in=["pending", "published", "returned"]), name="review_valid_status"),
            models.CheckConstraint(condition=return_reason_consistent(), name="review_return_reason_consistent"),
            models.CheckConstraint(
                condition=(models.Q(stayed_employed__isnull=True) | models.Q(stayed_employed=False)
                           | models.Q(offered_employment__isnull=True) | models.Q(offered_employment=True)),
                name="review_employment_consistent",
            ),
        ]


class StudentProfile(models.Model):
    """Private preferences; an empty record is not a completed profile."""
    student = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                   related_name="practice_profile")
    course = models.PositiveSmallIntegerField(null=True, blank=True,
                                             validators=[MinValueValidator(1), MaxValueValidator(6)])
    direction = models.CharField(max_length=120, blank=True, default="")
    skills = models.JSONField(default=list, blank=True, validators=[validate_labels])
    interests = models.JSONField(default=list, blank=True, validators=[validate_labels])
    work_format = models.CharField(max_length=10, choices=Placement.Format.choices, null=True, blank=True)
    min_stipend_rub = models.PositiveIntegerField(null=True, blank=True,
                                                validators=[MaxValueValidator(2**31 - 1)])

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(course__isnull=True) | models.Q(course__gte=1, course__lte=6),
                name="student_profile_course_1_to_6",
            ),
            models.CheckConstraint(
                condition=models.Q(work_format__isnull=True) | models.Q(work_format__in=["onsite", "hybrid", "remote"]),
                name="student_profile_valid_format",
            ),
            models.CheckConstraint(
                condition=models.Q(min_stipend_rub__isnull=True) | models.Q(min_stipend_rub__gte=0, min_stipend_rub__lte=2**31-1),
                name="student_profile_valid_min_pay",
            ),
        ]


class FavoritePlacement(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name="favorite_placements")
    placement = models.ForeignKey(Placement, on_delete=models.CASCADE, related_name="saved_by")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["student", "placement"], name="unique_favorite_student_placement"),
        ]
        ordering = ["created_at", "pk"]


class Notification(models.Model):
    class Kind(models.TextChoices):
        STATUS_CHANGED = "status_changed", "Изменение статуса заявки"
        APPLICATION_SUBMITTED = "application_submitted", "Новая заявка"
        APPLICATION_RESUBMITTED = "application_resubmitted", "Повторная заявка"

    event = models.ForeignKey(ApplicationStatusEvent, on_delete=models.CASCADE, related_name="notifications")
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                  related_name="practice_notifications")
    kind = models.CharField(max_length=32, choices=Kind.choices)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(fields=["event", "recipient"], name="unique_notification_event_recipient"),
            models.CheckConstraint(
                condition=models.Q(kind__in=["status_changed", "application_submitted", "application_resubmitted"]),
                name="notification_valid_kind",
            ),
        ]
        indexes = [
            models.Index(fields=["recipient", "read_at"], name="notice_recipient_read_idx"),
            models.Index(fields=["recipient", "-created_at", "-id"], name="notice_recipient_time_idx"),
        ]
