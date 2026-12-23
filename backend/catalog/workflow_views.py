"""ФТ-04/05: приватное рассмотрение, исправление и завершение заявления."""
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import serializers, status
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .application_views import ApplicationSummarySerializer, StrictObjectSerializer, StrictText
from .models import Application
from .roles import IsCurator, IsStudent


class ReturnInput(StrictObjectSerializer):
    reason = StrictText(max_length=1000)


class CorrectionInput(StrictObjectSerializer):
    motivation = StrictText(max_length=1000)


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
        rows = Application.objects.select_related("placement", "student").order_by("created_at", "pk")
        stage = request.query_params.get("status")
        if stage is not None:
            if stage not in Application.Status.values:
                raise serializers.ValidationError({"status": "Неизвестный статус."})
            rows = rows.filter(status=stage)
        return Response(QueueSerializer(rows, many=True).data)


def transition(rows, expected, target, **changes):
    """The first writer in the expected state wins; other decisions leave the row intact."""
    with transaction.atomic():
        if not rows.filter(status=expected).update(status=target, **changes):
            return Response({"detail": "Действие недоступно в текущем статусе."},
                            status=status.HTTP_409_CONFLICT)
        result = ApplicationSummarySerializer(rows.select_related("placement").get()).data
    return Response(result)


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
        body = (ReturnInput if action == "return" else StrictObjectSerializer)(data=request.data)
        body.is_valid(raise_exception=True)
        return transition(rows, *self.stages[action], return_reason=body.validated_data.get("reason", ""))


class ResubmitApplication(PrivateWorkflowView):
    permission_classes = [IsStudent]

    def post(self, request, pk):
        rows = Application.objects.filter(pk=pk, student=request.user)
        application = get_object_or_404(rows.only("status", "motivation"))
        body = CorrectionInput(data=request.data)
        body.is_valid(raise_exception=True)
        corrected = body.validated_data["motivation"]
        if application.status == Application.Status.RETURNED and corrected == application.motivation:
            raise serializers.ValidationError({"motivation": "Исправьте описание перед повторной подачей."})
        return transition(rows, Application.Status.RETURNED, Application.Status.SUBMITTED,
                          motivation=corrected, return_reason="")
