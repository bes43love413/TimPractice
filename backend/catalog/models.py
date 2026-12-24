from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.lookups import Exact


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
    name = models.CharField("Название", max_length=160, unique=True)
    district = models.CharField("Район", max_length=100)
    description = models.TextField("Описание")

    def __str__(self):
        return self.name


class Placement(models.Model):
    class Format(models.TextChoices):
        ONSITE = "onsite", "На площадке"
        HYBRID = "hybrid", "Гибридный"
        REMOTE = "remote", "Удалённый"

    organization = models.ForeignKey(Organization, related_name="placements", on_delete=models.PROTECT)
    title = models.CharField("Название места", max_length=160)
    direction = models.CharField("Направление", max_length=120)
    min_course = models.PositiveSmallIntegerField("Минимальный курс", validators=[MinValueValidator(1), MaxValueValidator(6)])
    work_format = models.CharField("Формат", max_length=10, choices=Format.choices)
    skills = models.TextField("Навыки", help_text="Короткий перечень через запятую.")
    stipend_rub = models.PositiveIntegerField("Предлагаемая оплата в месяц, ₽", null=True, blank=True,
                                             help_text="Пусто: сумма неизвестна; 0: место без оплаты.")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["organization", "title"], name="unique_placement_at_org"),
            models.CheckConstraint(condition=models.Q(min_course__gte=1, min_course__lte=6), name="placement_course_1_to_6"),
            models.CheckConstraint(
                condition=models.Q(work_format__isnull=True) | models.Q(work_format__in=["onsite", "hybrid", "remote"]),
                name="placement_valid_work_format",
            ),
        ]
        ordering = ["id"]

    def __str__(self):
        return self.title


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
