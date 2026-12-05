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
        """
        Concurrency-safe accept. Status changes made while rejecting an offer
        (expired / already taken) are committed before the error is raised, so
        they are not lost to the transaction rollback.
        """
        offer, error = cls._accept_offer_locked(offer_id, provider)
        if error:
            raise DispatchConcurrencyError(error)
        return offer

    @classmethod
    @transaction.atomic
    def _accept_offer_locked(cls, offer_id, provider=None):
        try:
            offer = DispatchOffer.objects.select_for_update().get(id=offer_id)
        except DispatchOffer.DoesNotExist:
            return None, "Offer does not exist"

        if provider and offer.provider_id != provider.id:
            return None, "Provider does not match offer recipient"

        if offer.status != 'offered':
            return None, f"Offer is already in state '{offer.status}'"

        if timezone.now() > offer.expires_at:
            offer.status = 'expired'
            offer.save(update_fields=['status'])
            return None, "Offer has expired"

        # Lock service request row to prevent concurrent assignment
        service_request = ServiceRequest.objects.select_for_update().get(id=offer.service_request_id)

        if service_request.assigned_provider is not None:
            offer.status = 'rejected'
            offer.save(update_fields=['status'])
            return None, "Service request is already assigned to another provider"

        if service_request.status not in ['requested', 'matching']:
            offer.status = 'rejected'
            offer.save(update_fields=['status'])
            return None, f"Service request cannot be accepted in state '{service_request.status}'"

        offer.status = 'accepted'
        offer.save(update_fields=['status'])

        # Expire all competing offers
        DispatchOffer.objects.filter(
            service_request=service_request,
            status='offered'
        ).exclude(id=offer.id).update(status='expired')

        service_request.assigned_provider = offer.provider
        service_request.save(update_fields=['assigned_provider', 'updated_at'])

        RequestStateMachine.transition_to(
            service_request=service_request,
            new_status='assigned',
            actor=offer.provider.user,
            reason=f"Offer accepted by provider {offer.provider.user.phone_number}"
        )

        return offer, None

    @classmethod
    def auto_dispatch(cls, service_request: ServiceRequest, initial_radius_km: int = 15,
                      max_candidates: int = 5, exclude_provider=None) -> int:
        """
        Finds the closest verified, online providers and sends each of them an offer + SMS.
        Advances request state from 'requested' to 'matching'.
        """
        from django.contrib.gis.db.models.functions import Distance
        from django.contrib.gis.measure import D
        from apps.providers.models import ProviderProfile

        RequestStateMachine.transition_to(
            service_request=service_request,
            new_status='matching',
            reason=f"Automated radius matching initiated (Radius: {initial_radius_km}km)"
        )

        candidates = ProviderProfile.objects.filter(
            verification_status='verified',
            is_online=True,
            user__is_active=True,
        ).exclude(user_id=service_request.customer_id).select_related('user')
        if exclude_provider is not None:
            candidates = candidates.exclude(pk=exclude_provider.pk)

        if service_request.pickup_location:
            candidates = (
                candidates.filter(
                    current_location__isnull=False,
                    current_location__distance_lte=(service_request.pickup_location, D(km=initial_radius_km)),
                )
                .annotate(distance=Distance('current_location', service_request.pickup_location))
                .order_by('distance')
            )

        offers_created = 0
        for provider in candidates[:max_candidates]:
            cls.create_offer(service_request, provider)
            offers_created += 1

            try:
                from apps.notifications.tasks import send_transactional_sms_task
                area = service_request.pickup_address or 'কাছাকাছি'
                msg = f"জরুরি রোডসাইড রিকোয়েস্ট! এলাকা: {area}। গ্রহণ করতে অ্যাপ চেক করুন।"
                send_transactional_sms_task.delay(
                    phone=provider.user.phone_number,
                    message=msg,
                    template_key="PROVIDER_JOB_OFFER",
                    user_id=str(provider.user.id)
                )
            except Exception as sms_err:
                logger.error(f"Failed to dispatch SMS to provider: {sms_err}")

        if offers_created == 0:
            logger.warning("No available providers within %skm for request %s", initial_radius_km, service_request.id)
        return offers_created
