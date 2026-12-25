"""Authenticated, recipient-scoped inbox and idempotent read state."""
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.parsers import JSONParser
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from .application_views import StrictObjectSerializer
from .models import Notification
from .roles import CURATOR, STUDENT, domain_role


class HasInbox(BasePermission):
    def has_permission(self, request, view):
        return domain_role(request.user) in (STUDENT, CURATOR)


def inbox(user):
    rows = Notification.objects.filter(recipient=user)
    role = domain_role(user)
    if role == STUDENT:
        return rows.filter(kind=Notification.Kind.STATUS_CHANGED, event__application__student=user)
    if role == CURATOR:
        return rows.filter(kind__in=[Notification.Kind.APPLICATION_SUBMITTED, Notification.Kind.APPLICATION_RESUBMITTED])
    return rows.none()


class NotificationSerializer(serializers.ModelSerializer):
    event = serializers.IntegerField(source="event_id")
    application = serializers.IntegerField(source="event.application_id")
    placement_title = serializers.CharField(source="event.application.placement.title")
    previous_status = serializers.CharField(source="event.previous_status")
    status = serializers.CharField(source="event.new_status")
    is_read = serializers.SerializerMethodField()
    message = serializers.SerializerMethodField()
    reason = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = ["id", "event", "application", "placement_title", "kind", "previous_status",
                  "status", "message", "reason", "created_at", "read_at", "is_read"]
        read_only_fields = fields

    def get_is_read(self, row):
        return row.read_at is not None

    def get_message(self, row):
        app = row.event.application
        username = app.student.get_username()
        if row.kind == Notification.Kind.APPLICATION_SUBMITTED:
            return f"Студент {username} подал заявку №{app.pk}."
        if row.kind == Notification.Kind.APPLICATION_RESUBMITTED:
            return f"Студент {username} повторно подал заявку №{app.pk}."
        messages = {
            "submitted": "отправлена повторно",
            "returned": "возвращена на доработку",
            "approved": "согласована",
            "completed": "практика подтверждена",
        }
        return f"Заявка №{app.pk}: {messages[row.event.new_status]}."

    def get_reason(self, row):
        return row.event.comment if row.kind == Notification.Kind.STATUS_CHANGED and row.event.new_status == "returned" else ""


class ListParams(StrictObjectSerializer):
    unread = serializers.ChoiceField(choices=["true", "false"], required=False)
    limit = serializers.IntegerField(min_value=1, max_value=100, default=30)
    offset = serializers.IntegerField(min_value=0, max_value=2**31 - 1, default=0)

    def to_internal_value(self, data):
        if hasattr(data, "getlist"):
            errors = {key: "Укажите одно значение параметра."
                      for key in data if len(data.getlist(key)) != 1}
            if errors:
                raise serializers.ValidationError(errors)
        return super().to_internal_value(data)


class StrictBoolean(serializers.BooleanField):
    def to_internal_value(self, value):
        if type(value) is not bool:
            raise serializers.ValidationError("Ожидается логическое значение true или false.")
        return value


class ReadInput(StrictObjectSerializer):
    is_read = StrictBoolean()


@method_decorator(never_cache, name="dispatch")
class PrivateNotificationView(APIView):
    permission_classes = [HasInbox]
    parser_classes = [JSONParser]


class Notifications(PrivateNotificationView):
    def get(self, request):
        params = ListParams(data=request.query_params)
        params.is_valid(raise_exception=True)
        values = params.validated_data
        rows = inbox(request.user)
        unread_count = rows.filter(read_at__isnull=True).count()
        if values.get("unread") is not None:
            rows = rows.filter(read_at__isnull=values["unread"] == "true")
        count = rows.count()
        offset, limit = values["offset"], values["limit"]
        results = rows.select_related("event__application__placement", "event__application__student").order_by(
            "-created_at", "-pk",
        )[offset:offset + limit]
        return Response({"count": count, "unread_count": unread_count, "results": NotificationSerializer(results, many=True).data})


class UnreadNotificationCount(PrivateNotificationView):
    def get(self, request):
        return Response({"unread_count": inbox(request.user).filter(read_at__isnull=True).count()})


class NotificationReadState(PrivateNotificationView):
    def patch(self, request, pk):
        body = ReadInput(data=request.data)
        body.is_valid(raise_exception=True)
        rows = inbox(request.user).filter(pk=pk)
        with transaction.atomic():
            if body.validated_data["is_read"]:
                # Preserve the timestamp if this was previously marked read.
                rows.filter(read_at__isnull=True).update(read_at=timezone.now())
            else:
                rows.filter(read_at__isnull=False).update(read_at=None)
            row = get_object_or_404(rows.select_related("event__application__placement", "event__application__student"))
            return Response(NotificationSerializer(row).data)
