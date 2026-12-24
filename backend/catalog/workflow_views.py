"""ФТ-04/05: приватное рассмотрение, исправление и завершение заявления."""
from datetime import date

from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import serializers, status
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .application_views import ApplicationSummarySerializer, StrictObjectSerializer, StrictText
from .application_history import UNSPECIFIED, change_application
from .models import Application
from .roles import IsCurator, IsStudent


class StrictEventId(serializers.IntegerField):
    def to_internal_value(self, value):
        if type(value) is not int:
            raise serializers.ValidationError("Укажите целый идентификатор события.")
        return super().to_internal_value(value)


class VersionedInput(StrictObjectSerializer):
    expected_event_id = StrictEventId(required=False, allow_null=True, min_value=1, max_value=2**63 - 1)


class ReturnInput(VersionedInput):
    reason = StrictText(max_length=1000)


class DecisionInput(VersionedInput):
    comment = StrictText(max_length=1000, required=False, allow_blank=True)


class CorrectionInput(VersionedInput):
    motivation = StrictText(max_length=1000)


class QueueParameters(serializers.Serializer):
    status = serializers.ChoiceField(choices=Application.Status.values, required=False)
    date_from = serializers.DateField(input_formats=["%Y-%m-%d"], required=False)
    date_to = serializers.DateField(input_formats=["%Y-%m-%d"], required=False)
    sort = serializers.ChoiceField(choices=["oldest", "newest"], default="oldest")
    include_summary = serializers.ChoiceField(choices=["0", "1"], default="0")

    def to_internal_value(self, data):
        errors = {}
        for key in data:
            if key not in self.fields:
                errors[key] = ["Неизвестный параметр."]
            elif len(data.getlist(key)) != 1 or not data[key].strip():
                errors[key] = ["Укажите одно непустое значение."]
            elif key in ("date_from", "date_to"):
                try:
                    if date.fromisoformat(data[key]).isoformat() != data[key]:
                        raise ValueError()
                except ValueError:
                    errors[key] = ["Укажите дату в формате ГГГГ-ММ-ДД."]
        if errors:
            raise serializers.ValidationError(errors)
        return super().to_internal_value(data)

    def validate(self, attrs):
        if attrs.get("date_from") and attrs.get("date_to") and attrs["date_from"] > attrs["date_to"]:
            raise serializers.ValidationError({"date_to": "Конечная дата не может быть раньше начальной."})
        return attrs


class QueueSerializer(ApplicationSummarySerializer):
    student_username = serializers.CharField(source="student.username", read_only=True)

    class Meta(ApplicationSummarySerializer.Meta):
        fields = [*ApplicationSummarySerializer.Meta.fields, "student_username"]
        read_only_fields = fields


@method_decorator(never_cache, name="dispatch")
class PrivateWorkflowView(APIView):
    parser_classes = [JSONParser]


class CuratorApplications(PrivateWorkflowView):
    permission_classes = [IsCurator]

    def get(self, request):
        params = QueueParameters(data=request.query_params)
        params.is_valid(raise_exception=True)
        filters = params.validated_data
        rows = Application.objects.select_related("placement", "student").prefetch_related("status_events")
        if "date_from" in filters:
            rows = rows.filter(created_at__date__gte=filters["date_from"])
        if "date_to" in filters:
            rows = rows.filter(created_at__date__lte=filters["date_to"])
        if filters["include_summary"] == "1":
            counts = dict.fromkeys(Application.Status.values, 0)
            for item in rows.order_by().values("status").annotate(total=Count("pk")):
                counts[item["status"]] = item["total"]
        if "status" in filters:
            rows = rows.filter(status=filters["status"])
        ordering = ("-created_at", "-pk") if filters["sort"] == "newest" else ("created_at", "pk")
        results = QueueSerializer(rows.order_by(*ordering), many=True).data
        if filters["include_summary"] == "1":
            return Response({"results": results, "total": sum(counts.values()), "counts": counts,
                             "pending_count": counts[Application.Status.SUBMITTED]})
        return Response(results)


class CuratorDecision(PrivateWorkflowView):
    permission_classes = [IsCurator]
    stages = {
        "return": (Application.Status.SUBMITTED, Application.Status.RETURNED),
        "approve": (Application.Status.SUBMITTED, Application.Status.APPROVED),
        "complete": (Application.Status.APPROVED, Application.Status.COMPLETED),
    }

    def post(self, request, pk, action):
        rows = Application.objects.filter(pk=pk)
        get_object_or_404(rows.only("pk"))
        body = (ReturnInput if action == "return" else DecisionInput)(data=request.data)
        body.is_valid(raise_exception=True)
        values = body.validated_data
        reason = values.get("reason", "")
        result = change_application(rows, *self.stages[action], actor=request.user,
            expected_event_id=values.get("expected_event_id", UNSPECIFIED),
            return_reason=reason, comment=reason if action == "return" else values.get("comment", ""))
        return Response(ApplicationSummarySerializer(result).data)


class ResubmitApplication(PrivateWorkflowView):
    permission_classes = [IsStudent]

    def post(self, request, pk):
        rows = Application.objects.filter(pk=pk, student=request.user)
        get_object_or_404(rows.only("pk"))
        body = CorrectionInput(data=request.data)
        body.is_valid(raise_exception=True)
        values = body.validated_data
        result = change_application(rows, Application.Status.RETURNED, Application.Status.SUBMITTED,
            actor=request.user, expected_event_id=values.get("expected_event_id", UNSPECIFIED),
            motivation=values["motivation"], return_reason="")
        return Response(ApplicationSummarySerializer(result).data)
