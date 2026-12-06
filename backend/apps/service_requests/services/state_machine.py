import logging
from django.db import transaction
from apps.service_requests.models import ServiceRequest, ServiceRequestEvent

logger = logging.getLogger(__name__)


class InvalidTransitionError(Exception):
    """Raised when a service request is asked to move to a state the lifecycle does not permit."""

    def __init__(self, from_status, to_status, message=None):
        self.from_status = from_status
        self.to_status = to_status
        super().__init__(message or f"Transition '{from_status}' -> '{to_status}' is not permitted")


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
    TERMINAL_STATES = frozenset(s for s, nxt in ALLOWED_TRANSITIONS.items() if not nxt)
    KNOWN_STATES = frozenset(s for s, _ in ServiceRequest.STATUS_CHOICES)

    @classmethod
    def can_transition(cls, from_status: str, to_status: str) -> bool:
        return to_status in cls.ALLOWED_TRANSITIONS.get(from_status, [])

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
        """Move a request to new_status, or raise InvalidTransitionError.

        The current status is re-read from the database under a row lock, so a stale in-memory
        instance cannot be used to skip a state. force=True (operator override) bypasses the
        transition table but never allows an undeclared status, and is recorded in the event.
        """
        if new_status not in cls.KNOWN_STATES:
            raise InvalidTransitionError(service_request.status, new_status, f"Unknown status '{new_status}'")

        locked = ServiceRequest.objects.select_for_update().get(pk=service_request.pk)
        old_status = locked.status

        if old_status == new_status:
            service_request.status = old_status
            return service_request

        if not cls.can_transition(old_status, new_status):
            if not force:
                raise InvalidTransitionError(old_status, new_status)
            logger.warning(
                f"Forced transition '{old_status}' -> '{new_status}' on Request #{service_request.pk} by {actor}"
            )
            reason = f"[FORCED] {reason}".strip()

        ServiceRequestEvent.objects.create(
            service_request=locked,
            from_status=old_status,
            to_status=new_status,
            actor=actor,
            reason=reason
        )

        locked.status = new_status
        locked.save(update_fields=['status', 'updated_at'])
        service_request.status = locked.status
        service_request.updated_at = locked.updated_at
        return service_request
