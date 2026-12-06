import logging
from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from apps.dispatch.models import DispatchOffer
from apps.service_requests.models import ServiceRequest
from apps.service_requests.services.state_machine import RequestStateMachine

logger = logging.getLogger(__name__)

class DispatchConcurrencyError(Exception):
    """Raised when concurrent operations conflict on dispatch offers."""
    pass

class DispatchService:
    DEFAULT_TIMEOUT_SECONDS = 60

    @classmethod
    def create_offer(cls, service_request: ServiceRequest, provider, timeout_seconds: int = None) -> DispatchOffer:
        if timeout_seconds is None:
            timeout_seconds = cls.DEFAULT_TIMEOUT_SECONDS
        expires_at = timezone.now() + timedelta(seconds=timeout_seconds)
        offer, created = DispatchOffer.objects.get_or_create(
            service_request=service_request,
            provider=provider,
            defaults={'expires_at': expires_at, 'status': 'offered'}
        )
        if not created:
            offer.status = 'offered'
            offer.expires_at = expires_at
            offer.save(update_fields=['status', 'expires_at'])
        return offer

    @classmethod
    def accept_offer(cls, offer_id, provider=None) -> DispatchOffer:
        """Single-winner acceptance of a dispatch offer.

        Lock order is always service request -> offer. Every contender queues on the parent request
        row before touching any offer row, so the winner can expire competing offers without waiting
        on locks held by losers (the previous offer -> request order deadlocked under contention).
        Rejected/expired outcomes are committed before the error is raised, so they persist.
        """
        with transaction.atomic():
            offer, failure = cls._accept_offer_locked(offer_id, provider)
        if failure:
            raise DispatchConcurrencyError(failure)
        return offer

    @classmethod
    def _accept_offer_locked(cls, offer_id, provider):
        request_id = DispatchOffer.objects.filter(id=offer_id).values_list('service_request_id', flat=True).first()
        if request_id is None:
            return None, "Offer does not exist"

        # 1. Lock the parent service request first (serialization point for all contenders)
        service_request = ServiceRequest.objects.select_for_update().get(id=request_id)
        # 2. Then lock the offer
        offer = DispatchOffer.objects.select_for_update().get(id=offer_id)

        if provider and offer.provider_id != provider.id:
            return offer, "Provider does not match offer recipient"

        if offer.status == 'accepted':
            return offer, "Offer is already in state 'accepted'"

        if service_request.assigned_provider_id is not None:
            if offer.status == 'offered':
                offer.status = 'rejected'
                offer.save(update_fields=['status'])
            return offer, "Service request is already assigned to another provider"

        if offer.status != 'offered':
            return offer, f"Offer is already in state '{offer.status}'"

        if timezone.now() > offer.expires_at:
            offer.status = 'expired'
            offer.save(update_fields=['status'])
            return offer, "Offer has expired"

        if service_request.status not in ['requested', 'matching']:
            offer.status = 'rejected'
            offer.save(update_fields=['status'])
            return offer, f"Service request cannot be accepted in state '{service_request.status}'"

        # Mark offer as accepted
        offer.status = 'accepted'
        offer.save(update_fields=['status'])

        # Expire all competing offers
        DispatchOffer.objects.filter(
            service_request=service_request,
            status='offered'
        ).exclude(id=offer.id).update(status='expired')

        # Assign provider and transition state
        service_request.assigned_provider = offer.provider
        service_request.save(update_fields=['assigned_provider', 'updated_at'])

        RequestStateMachine.transition_to(
            service_request=service_request,
            new_status='assigned',
            actor=offer.provider.user,
            reason=f"Offer accepted by provider {offer.provider.user.phone_number}"
        )

        return offer, None

    MAX_OFFERS = 5

    KNN_OVERFETCH = 2

    @classmethod
    def find_candidates(cls, location, search_radius_km, limit=None):
        """Candidate set M(q): verified, online providers within min(R_p, delta) of the incident,
        nearest first, as a list of at most `limit` ProviderProfile objects.

        The index-assisted KNN operator (<->) ranks by spherical distance, which can swap near-ties
        relative to the exact spheroidal distance. We therefore take KNN_OVERFETCH x limit rows from
        the GiST index and re-rank them by exact ST_Distance. The user join is a separate prefetch
        query so it does not prevent the planner from using the KNN index scan."""
        if location is None:
            return []
        limit = limit or cls.MAX_OFFERS
        shortlist = cls.candidate_shortlist_queryset(location, search_radius_km, limit * cls.KNN_OVERFETCH)
        return sorted(shortlist, key=lambda p: p.distance.m)[:limit]

    @classmethod
    def candidate_shortlist_queryset(cls, location, search_radius_km, size):
        from django.contrib.gis.db.models.functions import Distance, GeometryDistance
        from django.contrib.gis.measure import D
        from django.db.models import F
        from apps.providers.models import ProviderProfile

        return (
            ProviderProfile.objects
            .filter(verification_status='verified', is_online=True)
            .filter(current_location__dwithin=(location, D(km=search_radius_km)))
            .filter(current_location__dwithin=(location, F('service_radius_km') * 1000))
            .annotate(distance=Distance('current_location', location))
            .prefetch_related('user')
            .order_by(GeometryDistance('current_location', location))[:size]
        )

    @classmethod
    def auto_dispatch(cls, service_request: ServiceRequest, initial_radius_km: int = 15) -> int:
        """
        Automatically locates candidate verified active mechanics and dispatches offers.
        Advances request state from 'requested' to 'matching'.
        """
        RequestStateMachine.transition_to(
            service_request=service_request,
            new_status='matching',
            reason=f"Automated radius matching initiated (Radius: {initial_radius_km}km)"
        )

        candidates = cls.find_candidates(service_request.pickup_location, initial_radius_km)
        offers_created = 0

        for provider in candidates:
            cls.create_offer(service_request, provider)
            offers_created += 1

            # Dispatch SMS alert to mechanic
            try:
                from apps.notifications.tasks import send_transactional_sms_task
                msg = f"জরুরি রোডসাইড রিকোয়েস্ট! এলাকা: {service_request.pickup_address or 'কাছাকাছি'}। গ্রহণ করতে অ্যাপ চেক করুন।"
                send_transactional_sms_task.delay(
                    phone=provider.user.phone_number,
                    message=msg,
                    template_key="PROVIDER_JOB_OFFER",
                    user_id=str(provider.user.id)
                )
            except Exception as sms_err:
                logger.error(f"Failed to dispatch SMS to provider: {sms_err}")

        return offers_created
