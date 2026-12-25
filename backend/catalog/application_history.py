from django.db import transaction
from django.db.models import OuterRef, Subquery, prefetch_related_objects
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.exceptions import APIException

from .models import Application, ApplicationStatusEvent


UNSPECIFIED = object()
TRANSITIONS = {
    Application.Status.SUBMITTED: {Application.Status.RETURNED, Application.Status.APPROVED},
    Application.Status.RETURNED: {Application.Status.SUBMITTED},
    Application.Status.APPROVED: {Application.Status.COMPLETED},
    Application.Status.COMPLETED: set(),
}


class ApplicationConflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "Действие недоступно в текущем статусе. Обновите заявку."
    default_code = "conflict"


def record_application_event(application, *, previous_status, actor, comment="",
                             previous_motivation="", previous_return_reason=""):
    # The caller holds the transaction that creates or changes the application.
    event = ApplicationStatusEvent.objects.create(
        application=application, actor=actor, previous_status=previous_status, new_status=application.status,
        comment=comment, motivation=application.motivation, previous_motivation=previous_motivation,
        previous_return_reason=previous_return_reason,
        **({"occurred_at": application.created_at} if not previous_status else {}),
    )
    from .notification_service import notify_application_event
    notify_application_event(event)
    return event


def current_event(rows):
    latest = ApplicationStatusEvent.objects.filter(application_id=OuterRef("pk")).order_by("-pk")
    return rows.annotate(latest_event_id=Subquery(latest.values("pk")[:1]))


def change_application(rows, expected, target, *, actor, expected_event_id=UNSPECIFIED, comment="", **changes):
    if target not in TRANSITIONS.get(expected, ()):
        raise ValueError("Unsupported application transition")
    previous = get_object_or_404(current_event(rows).only("status", "motivation", "return_reason"))
    if previous.status != expected:
        raise ApplicationConflict()
    if expected_event_id is not UNSPECIFIED and previous.latest_event_id != expected_event_id:
        raise ApplicationConflict()
    if "motivation" in changes and changes["motivation"] == previous.motivation:
        raise serializers.ValidationError({"motivation": "Исправьте описание перед повторной подачей."})

    # A conditional update also compares the latest event. A stale decision must
    # not win even if another return/resubmit cycle restored the same status.
    candidates = current_event(rows).filter(
        pk=previous.pk, status=expected, motivation=previous.motivation,
        return_reason=previous.return_reason, latest_event_id=previous.latest_event_id,
    )
    with transaction.atomic():
        if candidates.update(status=target, **changes) != 1:
            raise ApplicationConflict()
        application = rows.select_related("placement").get()
        correction = expected == Application.Status.RETURNED
        record_application_event(
            application, previous_status=expected, actor=actor, comment=comment,
            previous_motivation=previous.motivation if correction else "",
            previous_return_reason=previous.return_reason if correction else "",
        )
        prefetch_related_objects([application], "status_events")
        return application
