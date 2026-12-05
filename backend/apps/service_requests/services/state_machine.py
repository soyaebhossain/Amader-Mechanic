import logging
from django.db import transaction
from django.core.exceptions import ValidationError
from apps.service_requests.models import ServiceRequest, ServiceRequestEvent

logger = logging.getLogger(__name__)


class InvalidTransition(ValidationError):
    """Raised when a status change is not allowed by the lifecycle."""

class RequestStateMachine:
    ALLOWED_TRANSITIONS = {
        'requested': ['matching', 'assigned', 'cancelled'],
        'matching': ['assigned', 'requested', 'cancelled'],
        'assigned': ['en_route', 'cancelled', 'matching'],
        'en_route': ['arrived', 'cancelled'],
        'arrived': ['inspection', 'in_progress', 'cancelled'],
        'inspection': ['awaiting_quote_approval', 'in_progress', 'cancelled'],
        'awaiting_quote_approval': ['in_progress', 'awaiting_payment', 'cancelled'],
        'in_progress': ['awaiting_payment', 'completed', 'cancelled'],
        'awaiting_payment': ['completed', 'cancelled'],
        'completed': [],
        'cancelled': [],
    }

    @classmethod
    @transaction.atomic
    def transition_to(
        cls,
        service_request: ServiceRequest,
        new_status: str,
        actor=None,
        reason: str = "",
        force: bool = False
    ) -> ServiceRequest:
        # Re-read the row under a lock so two concurrent transitions cannot both win
        locked = ServiceRequest.objects.select_for_update().get(pk=service_request.pk)
        old_status = locked.status

        if old_status == new_status:
            service_request.status = old_status
            return service_request

        valid_next_states = cls.ALLOWED_TRANSITIONS.get(old_status, [])
        if new_status not in valid_next_states:
            if not force:
                raise InvalidTransition(
                    f"Request #{service_request.id} cannot move from '{old_status}' to '{new_status}'."
                )
            logger.warning(
                "Forced irregular transition %s -> %s for Request #%s", old_status, new_status, service_request.id
            )

        # Record event
        ServiceRequestEvent.objects.create(
            service_request=service_request,
            from_status=old_status,
            to_status=new_status,
            actor=actor,
            reason=reason
        )

        locked.status = new_status
        locked.save(update_fields=['status', 'updated_at'])
        # Keep the caller's instance in sync with the database
        service_request.status = locked.status
        service_request.updated_at = locked.updated_at
        return service_request
