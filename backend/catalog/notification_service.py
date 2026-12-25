"""Create inbox entries from a successfully recorded application event."""
from django.contrib.auth import get_user_model
from django.db import transaction

from .models import Application, Notification
from .roles import CURATOR, ROLE_GROUPS, STUDENT, domain_role


@transaction.atomic
def notify_application_event(event):
    """Call inside the application's history transaction; retries are idempotent."""
    application = event.application
    previous, current = event.previous_status, event.new_status

    if previous and previous != current and domain_role(application.student) == STUDENT:
        Notification.objects.get_or_create(
            event=event, recipient_id=application.student_id,
            defaults={"kind": Notification.Kind.STATUS_CHANGED},
        )

    if current == Application.Status.SUBMITTED and previous in ("", Application.Status.RETURNED):
        kind = (Notification.Kind.APPLICATION_SUBMITTED if not previous
                else Notification.Kind.APPLICATION_RESUBMITTED)
        # Until the project has assigned curators, its queue is shared by every
        # active account with the curator role. Ambiguous dual-role accounts see neither queue.
        curators = (get_user_model().objects.filter(is_active=True, groups__name=ROLE_GROUPS[CURATOR])
                    .exclude(groups__name=ROLE_GROUPS[STUDENT]).values_list("pk", flat=True).distinct())
        for recipient_id in curators:
            Notification.objects.get_or_create(
                event=event, recipient_id=recipient_id, defaults={"kind": kind},
            )
