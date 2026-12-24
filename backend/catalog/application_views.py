"""Private, session-authenticated student endpoints for ФТ-03."""
from collections.abc import Mapping

from django.db import transaction
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import serializers, status
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .application_history import record_application_event
from .models import Application, ApplicationStatusEvent, Placement
from .roles import IsStudent


class StrictText(serializers.CharField):
    def to_internal_value(self, value):
        if not isinstance(value, str):
            raise serializers.ValidationError("Укажите текст.")
        return super().to_internal_value(value)


class StrictObjectSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if isinstance(data, Mapping):
            extra = data.keys() - self.fields.keys()
            if extra:
                raise serializers.ValidationError({key: "Неизвестное поле." for key in extra})
        return super().to_internal_value(data)


class SubmissionSerializer(StrictObjectSerializer):
    placement = serializers.PrimaryKeyRelatedField(
        queryset=Placement.objects.public().select_related("organization", "reference"),
        pk_field=serializers.IntegerField(min_value=1, max_value=2**63 - 1),
    )
    motivation = StrictText(max_length=1000)

    def validate_placement(self, placement):
        if not placement.can_apply:
            raise serializers.ValidationError(placement.admission_label + ". Подать заявку нельзя.")
        return placement


class ApplicationEventSerializer(serializers.ModelSerializer):
    # The client already uses status/reason; keep those read-only aliases.
    status = serializers.CharField(source="new_status", read_only=True)
    reason = serializers.CharField(source="comment", read_only=True)

    class Meta:
        model = ApplicationStatusEvent
        fields = ["id", "occurred_at", "previous_status", "new_status", "comment", "motivation",
                  "previous_motivation", "previous_return_reason", "status", "reason"]
        read_only_fields = fields


class ApplicationSummarySerializer(serializers.ModelSerializer):
    placement_title = serializers.CharField(source="placement.title", read_only=True)
    history = ApplicationEventSerializer(source="status_events", many=True, read_only=True)
    history_complete = serializers.SerializerMethodField()

    def get_history_complete(self, instance):
        events = list(instance.status_events.all())
        return bool(events and events[0].previous_status == "")

    class Meta:
        model = Application
        fields = ["id", "placement", "placement_title", "motivation", "status", "return_reason", "created_at", "history", "history_complete"]
        read_only_fields = fields


@method_decorator(never_cache, name="dispatch")
class StudentApplications(APIView):
    permission_classes = [IsStudent]
    parser_classes = [JSONParser]

    def get(self, request):
        applications = (Application.objects.filter(student=request.user).select_related("placement").prefetch_related("status_events")
                        .order_by("-created_at", "-pk"))
        return Response(ApplicationSummarySerializer(applications, many=True).data)

    def post(self, request):
        submission = SubmissionSerializer(data=request.data)
        submission.is_valid(raise_exception=True)
        values = submission.validated_data
        # The database uniqueness constraint also protects repeated submissions.
        with transaction.atomic():
            placement = Placement.objects.select_for_update().select_related("organization").filter(
                pk=values["placement"].pk).first()
            if placement is None or not placement.can_apply:
                raise serializers.ValidationError({"placement": "Приём заявок больше не доступен."})
            application, created = Application.objects.get_or_create(
                student=request.user, placement=placement,
                defaults={"motivation": values["motivation"]},
            )
            if created:
                record_application_event(application, previous_status="", actor=request.user)
            result = ApplicationSummarySerializer(application).data
        if not created:
            return Response({"detail": "У вас уже есть заявка на это место."}, status=status.HTTP_409_CONFLICT)
        return Response(result, status=status.HTTP_201_CREATED)
