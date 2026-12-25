"""Анкета после практики, её модерация и открытая сводка организации."""
from django.db import transaction
from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .application_views import StrictObjectSerializer, StrictText
from .metrics import display_average, share_percent
from .models import Application, Organization, Placement, Review
from .roles import IsCurator, IsStudent
from .workflow_views import PrivateWorkflowView, ReturnInput


class JSONInteger(serializers.IntegerField):
    def to_internal_value(self, value):
        if type(value) is not int:
            raise serializers.ValidationError("Укажите целое число.")
        return super().to_internal_value(value)


class JSONBoolean(serializers.BooleanField):
    def to_internal_value(self, value):
        if type(value) is not bool:
            raise serializers.ValidationError("Укажите true, false или null.")
        return super().to_internal_value(value)


class ReviewForm(StrictObjectSerializer):
    rating = JSONInteger(min_value=1, max_value=5)
    tasks = StrictText(max_length=2000)
    had_mentor = JSONBoolean(allow_null=True, default=None)
    helped_with_report = JSONBoolean(allow_null=True, default=None)
    offered_employment = JSONBoolean(allow_null=True, default=None)
    stayed_employed = JSONBoolean(allow_null=True, default=None)
    actual_pay_rub = JSONInteger(min_value=0, max_value=2**31 - 1, allow_null=True, default=None)

    def validate(self, data):
        if data.get("stayed_employed") is True and data.get("offered_employment") is False:
            raise serializers.ValidationError({"offered_employment": "Ответ противоречит отметке «остался работать»."})
        return data


class NewReview(ReviewForm):
    application = JSONInteger(min_value=1, max_value=2**63 - 1)


class PrivateReview(serializers.ModelSerializer):
    placement_title = serializers.CharField(source="application.placement.title")

    class Meta:
        model = Review
        fields = ["id", "application", "placement_title", *ReviewForm().fields, "status", "return_reason"]


class PublicReview(serializers.ModelSerializer):
    """Текст и оценка, без заявок, аккаунтов, индивидуальной оплаты и замечаний куратора."""
    class Meta:
        model = Review
        fields = ["rating", "tasks"]


def reviews():
    return Review.objects.select_related("application__placement")


class StudentReviews(PrivateWorkflowView):
    permission_classes = [IsStudent]

    def get(self, request):
        rows = reviews().filter(application__student=request.user).order_by("-pk")
        return Response(PrivateReview(rows, many=True).data)

    def post(self, request):
        body = NewReview(data=request.data)
        body.is_valid(raise_exception=True)
        values = dict(body.validated_data)
        application = get_object_or_404(Application.objects.select_related("placement"),
                                        pk=values.pop("application"), student=request.user)
        if application.status != Application.Status.COMPLETED:
            return Response({"detail": "Куратор ещё не подтвердил прохождение практики."}, status=status.HTTP_409_CONFLICT)
        review, created = Review.objects.get_or_create(application=application, defaults=values)
        if not created:
            return Response({"detail": "Для этой заявки уже существует отзыв."}, status=status.HTTP_409_CONFLICT)
        return Response(PrivateReview(review).data, status=status.HTTP_201_CREATED)


class CuratorReviews(PrivateWorkflowView):
    permission_classes = [IsCurator]

    def get(self, request):
        rows = reviews().order_by("pk")
        stage = request.query_params.get("status")
        if stage is not None:
            if stage not in Review.Status.values:
                raise serializers.ValidationError({"status": "Неизвестный статус отзыва."})
            rows = rows.filter(status=stage)
        return Response(PrivateReview(rows, many=True).data)


def update_in_state(rows, expected, **changes):
    with transaction.atomic():
        if not rows.filter(status=expected).update(**changes):
            return Response({"detail": "Действие недоступно в текущем статусе отзыва."}, status=status.HTTP_409_CONFLICT)
        return Response(PrivateReview(rows.get()).data)


class ModerateReview(PrivateWorkflowView):
    permission_classes = [IsCurator]

    def post(self, request, pk, action):
        rows = reviews().filter(pk=pk)
        get_object_or_404(rows.values("pk"))
        returning = action in {"return", "recall"}
        body = (ReturnInput if returning else StrictObjectSerializer)(data=request.data)
        body.is_valid(raise_exception=True)
        expected = Review.Status.PUBLISHED if action == "recall" else Review.Status.PENDING
        target = Review.Status.RETURNED if returning else Review.Status.PUBLISHED
        return update_in_state(rows, expected, status=target,
                               return_reason=body.validated_data.get("reason", ""))


class CorrectReview(PrivateWorkflowView):
    permission_classes = [IsStudent]

    def post(self, request, pk):
        rows = reviews().filter(pk=pk, application__student=request.user)
        current = get_object_or_404(rows)
        body = ReviewForm(data=request.data)
        body.is_valid(raise_exception=True)
        if (current.status == Review.Status.RETURNED and
                all(getattr(current, key) == value for key, value in body.validated_data.items())):
            raise serializers.ValidationError({"detail": "Исправьте анкету перед повторной отправкой."})
        return update_in_state(rows, Review.Status.RETURNED, status=Review.Status.PENDING,
                               return_reason="", **body.validated_data)


@method_decorator(never_cache, name="dispatch")
class PublicScopeView(APIView):
    permission_classes = [AllowAny]

    def published(self, pk, scope):
        """Сводка места не включает соседние места даже на том же предприятии."""
        rows = Review.objects.filter(status=Review.Status.PUBLISHED, application__placement__is_published=True,
                                     application__placement__organization__is_published=True)
        if scope == "placement":
            get_object_or_404(Placement.objects.public().values("pk"), pk=pk)
            return rows.filter(application__placement_id=pk)
        get_object_or_404(Organization.objects.filter(is_published=True).values("pk"), pk=pk)
        return rows.filter(application__placement__organization_id=pk)


class PublishedReviews(PublicScopeView):
    def get(self, request, pk, scope):
        rows = self.published(pk, scope).order_by("-pk")
        return Response(PublicReview(rows, many=True).data)


class ReviewStatistics(PublicScopeView):
    questions = ("had_mentor", "helped_with_report", "offered_employment", "stayed_employed")

    def get(self, request, pk, scope):
        metrics = {}
        for key in self.questions:
            metrics[f"{key}_yes"] = Count("pk", filter=Q(**{key: True}))
            metrics[f"{key}_answered"] = Count(key)
        totals = self.published(pk, scope).aggregate(review_count=Count("pk"), average_rating=Avg("rating"),
                                             average_pay_rub=Avg("actual_pay_rub"),
                                             pay_answer_count=Count("actual_pay_rub"), **metrics)
        for key in self.questions:
            yes = totals.pop(f"{key}_yes")
            answered = totals.pop(f"{key}_answered")
            totals[key] = {"yes": yes, "answered": answered,
                           "percent": share_percent(yes, answered)}
        for key in ("average_rating", "average_pay_rub"):
            totals[key] = display_average(totals[key])
        return Response(totals)
