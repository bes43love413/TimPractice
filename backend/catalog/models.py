from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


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
    min_course = models.PositiveSmallIntegerField("Минимальный курс", null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(6)])
    work_format = models.CharField("Формат", max_length=10, choices=Format.choices, null=True, blank=True)
    skills = models.TextField("Навыки", help_text="Короткий перечень через запятую.")
    stipend_rub = models.PositiveIntegerField("Предлагаемая оплата в месяц, ₽", null=True, blank=True,
                                             help_text="Пусто: сумма неизвестна; 0: место без оплаты.")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["organization", "title"], name="unique_placement_at_org"),
            models.CheckConstraint(condition=models.Q(min_course__gte=1, min_course__lte=6), name="placement_course_1_to_6"),
        ]
        ordering = ["id"]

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
    sources = models.JSONField()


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
        constraints = [models.CheckConstraint(condition=models.Q(rating__gte=1, rating__lte=5), name="review_rating_1_to_5")]
