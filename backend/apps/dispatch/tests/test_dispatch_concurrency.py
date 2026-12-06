import pytest
import concurrent.futures
from datetime import timedelta
from django.utils import timezone
from django.contrib.gis.geos import Point
from apps.accounts.models import User
from apps.providers.models import ProviderProfile
from apps.service_requests.models import ServiceRequest
from apps.dispatch.models import DispatchOffer
from apps.dispatch.services.dispatch_service import DispatchService, DispatchConcurrencyError

@pytest.mark.django_db(transaction=True)
def test_single_winner_in_dispatch_offer_acceptance():
    customer = User.objects.create(phone_number="+8801700000001", full_name="Customer 1")
    service_request = ServiceRequest.objects.create(
        customer=customer,
        status='matching',
        pickup_location=Point(90.4125, 23.8103, srid=4326),
        pickup_address="Gulshan 2, Dhaka"
    )

    user_a = User.objects.create(phone_number="+8801800000001", full_name="Mechanic A")
    provider_a = ProviderProfile.objects.create(user=user_a, provider_type="mechanic", verification_status="verified", is_online=True)

    user_b = User.objects.create(phone_number="+8801800000002", full_name="Mechanic B")
    provider_b = ProviderProfile.objects.create(user=user_b, provider_type="mechanic", verification_status="verified", is_online=True)

    offer_a = DispatchService.create_offer(service_request, provider_a, timeout_seconds=60)
    offer_b = DispatchService.create_offer(service_request, provider_b, timeout_seconds=60)

    # Provider A accepts first
    accepted = DispatchService.accept_offer(offer_a.id, provider=provider_a)
    assert accepted.status == 'accepted'

    # Provider B attempts to accept after already assigned
    with pytest.raises(DispatchConcurrencyError) as exc_info:
        DispatchService.accept_offer(offer_b.id, provider=provider_b)
    assert "already assigned" in str(exc_info.value) or "already in state" in str(exc_info.value)

    # Validate state of service request
    service_request.refresh_from_db()
    assert service_request.assigned_provider == provider_a
    assert service_request.status == 'assigned'

    # Validate status events logged
    events = list(service_request.status_events.all())
    assert any(e.to_status == 'assigned' for e in events)

@pytest.mark.django_db(transaction=True)
def test_expired_offer_rejection():
    customer = User.objects.create(phone_number="+8801700000002", full_name="Customer 2")
    service_request = ServiceRequest.objects.create(
        customer=customer,
        status='matching',
        pickup_location=Point(90.4125, 23.8103, srid=4326),
        pickup_address="Dhanmondi 32, Dhaka"
    )

    user = User.objects.create(phone_number="+8801800000003", full_name="Mechanic C")
    provider = ProviderProfile.objects.create(user=user, provider_type="mechanic", verification_status="verified", is_online=True)

    # Create offer already expired
    offer = DispatchOffer.objects.create(
        service_request=service_request,
        provider=provider,
        status='offered',
        expires_at=timezone.now() - timedelta(seconds=10)
    )

    with pytest.raises(DispatchConcurrencyError) as exc_info:
        DispatchService.accept_offer(offer.id, provider=provider)
    assert "expired" in str(exc_info.value)

    offer.refresh_from_db()
    assert offer.status == 'expired'


def _make_provider(phone, lon=90.4125, lat=23.8103, verified=True, online=True, radius_km=10):
    user = User.objects.create(phone_number=phone, full_name=f"Mechanic {phone[-3:]}")
    return ProviderProfile.objects.create(
        user=user, provider_type="mechanic",
        verification_status="verified" if verified else "pending", is_online=online,
        current_location=Point(lon, lat, srid=4326), service_radius_km=radius_km,
    )


@pytest.mark.django_db(transaction=True)
def test_concurrent_competing_accepts_single_winner_without_deadlock():
    """N providers accept their own offers at the same instant: exactly one wins and every loser
    gets a clean DispatchConcurrencyError (409), never a database deadlock (500)."""
    import threading
    from django.db import connection

    n = 12
    customer = User.objects.create(phone_number="+8801700000010", full_name="Customer C")
    service_request = ServiceRequest.objects.create(
        customer=customer, status='matching',
        pickup_location=Point(90.4125, 23.8103, srid=4326), pickup_address="Banani, Dhaka",
    )
    providers = [_make_provider(f"+88018100000{i:02d}") for i in range(n)]
    offers = [DispatchService.create_offer(service_request, p, timeout_seconds=60) for p in providers]

    barrier = threading.Barrier(n)
    outcomes = [None] * n

    def contender(i):
        try:
            connection.ensure_connection()
            barrier.wait()
            try:
                DispatchService.accept_offer(offers[i].id, provider=providers[i])
                outcomes[i] = "accepted"
            except DispatchConcurrencyError as e:
                outcomes[i] = f"rejected: {e}"
            except Exception as e:  # deadlocks etc. must not happen
                outcomes[i] = f"error: {type(e).__name__}: {e}"
        finally:
            connection.close()

    threads = [threading.Thread(target=contender, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    assert outcomes.count("accepted") == 1, outcomes
    assert not [o for o in outcomes if o.startswith("error")], outcomes
    assert all("already assigned" in o for o in outcomes if o.startswith("rejected")), outcomes

    service_request.refresh_from_db()
    assert service_request.status == 'assigned'
    assert DispatchOffer.objects.filter(service_request=service_request, status='accepted').count() == 1
    assert DispatchOffer.objects.filter(service_request=service_request, status='offered').count() == 0
    assert service_request.status_events.filter(to_status='assigned').count() == 1


@pytest.mark.django_db(transaction=True)
def test_auto_dispatch_offers_nearest_eligible_providers():
    from unittest import mock

    customer = User.objects.create(phone_number="+8801700000020", full_name="Customer D")
    service_request = ServiceRequest.objects.create(
        customer=customer, status='requested',
        pickup_location=Point(90.4125, 23.8103, srid=4326), pickup_address="Gulshan 1, Dhaka",
    )
    # ~1.1 km, ~2.2 km, ... east of the incident (0.01 deg lon ~ 1.02 km at this latitude)
    near = [_make_provider(f"+88019000000{i:02d}", lon=90.4125 + 0.01 * (i + 1)) for i in range(6)]
    _make_provider("+8801900000090", lon=90.4135, verified=False)            # unverified
    _make_provider("+8801900000091", lon=90.4135, online=False)              # offline
    _make_provider("+8801900000092", lon=90.4125 + 0.05, radius_km=2)        # ~5 km away, serves 2 km
    _make_provider("+8801900000093", lon=90.4125 + 0.30)                     # ~30 km, outside delta

    with mock.patch("apps.notifications.tasks.send_transactional_sms_task.delay") as sms:
        created = DispatchService.auto_dispatch(service_request, initial_radius_km=15)

    service_request.refresh_from_db()
    assert service_request.status == 'matching'
    assert created == DispatchService.MAX_OFFERS
    offered = list(DispatchOffer.objects.filter(service_request=service_request)
                   .values_list('provider_id', flat=True))
    assert set(offered) == {p.id for p in near[:DispatchService.MAX_OFFERS]}
    assert sms.call_count == DispatchService.MAX_OFFERS
