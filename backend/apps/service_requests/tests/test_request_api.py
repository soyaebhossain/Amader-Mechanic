import pytest
from django.contrib.gis.geos import Point
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.dispatch.models import DispatchOffer
from apps.providers.models import ProviderProfile
from apps.service_requests.models import ServiceRequest


def _client(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


@pytest.fixture
def customer(db):
    return User.objects.create_user('+8801711000001', full_name='Customer')


@pytest.fixture
def mechanic(db):
    user = User.objects.create_user('+8801811000001', full_name='Mechanic')
    return ProviderProfile.objects.create(
        user=user, verification_status='verified', is_online=True,
        current_location=Point(90.4066, 23.7937, srid=4326))


@pytest.mark.django_db
def test_create_request_saves_location_and_dispatches_nearby_mechanic(customer, mechanic, sms_outbox):
    far_user = User.objects.create_user('+8801911000001')
    ProviderProfile.objects.create(user=far_user, verification_status='verified', is_online=True,
                                   current_location=Point(91.8, 22.33, srid=4326))  # Chattogram, >200km away
    pending_user = User.objects.create_user('+8801911000002')
    ProviderProfile.objects.create(user=pending_user, verification_status='pending', is_online=True,
                                   current_location=Point(90.40, 23.79, srid=4326))

    res = _client(customer).post('/api/v1/service-requests/', {
        'pickup_address': 'বিজয় সরণি, ঢাকা', 'pickup_latitude': 23.7650, 'pickup_longitude': 90.3900,
        'problem_description': 'টায়ার পাংচার', 'urgency': 'HIGH'}, format='json')
    assert res.status_code == 201, res.data
    assert res.data['location'] == {'latitude': 23.765, 'longitude': 90.39}

    req = ServiceRequest.objects.get(pk=res.data['id'])
    assert req.status == 'matching'
    offers = list(DispatchOffer.objects.filter(service_request=req))
    assert [o.provider_id for o in offers] == [mechanic.id]
    assert sms_outbox.call_args.kwargs['phone'] == mechanic.user.phone_number


@pytest.mark.django_db
def test_create_request_requires_location(customer):
    res = _client(customer).post('/api/v1/service-requests/', {'pickup_address': 'ঢাকা'}, format='json')
    assert res.status_code == 400


@pytest.mark.django_db
def test_other_users_cannot_read_a_request(customer, mechanic):
    req = ServiceRequest.objects.create(customer=customer, pickup_location=Point(90.39, 23.76, srid=4326),
                                        pickup_address='Dhaka')
    stranger = User.objects.create_user('+8801711000099')
    assert _client(stranger).get(f'/api/v1/service-requests/{req.id}/').status_code == 403
    assert _client(customer).get(f'/api/v1/service-requests/{req.id}/').status_code == 200
    # An unrelated mechanic cannot see it either, until they hold an offer
    assert _client(mechanic.user).get(f'/api/v1/service-requests/{req.id}/').status_code == 403
    DispatchOffer.objects.create(service_request=req, provider=mechanic,
                                 expires_at='2099-01-01T00:00:00Z', status='offered')
    assert _client(mechanic.user).get(f'/api/v1/service-requests/{req.id}/').status_code == 200


@pytest.mark.django_db
def test_role_based_transitions(customer, mechanic):
    req = ServiceRequest.objects.create(customer=customer, pickup_location=Point(90.39, 23.76, srid=4326),
                                        pickup_address='Dhaka', status='assigned', assigned_provider=mechanic)
    url = f'/api/v1/service-requests/{req.id}/transition/'

    # Customer cannot mark the mechanic as arrived
    assert _client(customer).post(url, {'status': 'en_route'}, format='json').status_code == 403
    # Mechanic moves the job forward
    assert _client(mechanic.user).post(url, {'status': 'en_route'}, format='json').status_code == 200
    assert _client(mechanic.user).post(url, {'status': 'arrived'}, format='json').status_code == 200
    # Skipping states is refused
    assert _client(mechanic.user).post(url, {'status': 'completed'}, format='json').status_code == 403
    # Strangers get 404
    stranger = User.objects.create_user('+8801711000098')
    assert _client(stranger).post(url, {'status': 'cancelled'}, format='json').status_code == 404

    req.refresh_from_db()
    assert req.status == 'arrived'
    assert [e.to_status for e in req.status_events.order_by('timestamp')] == ['en_route', 'arrived']


@pytest.mark.django_db
def test_my_active_request(customer):
    assert _client(customer).get('/api/v1/service-requests/me/active/').status_code == 204
    req = ServiceRequest.objects.create(customer=customer, pickup_location=Point(90.39, 23.76, srid=4326),
                                        pickup_address='Dhaka', status='matching')
    res = _client(customer).get('/api/v1/service-requests/me/active/')
    assert res.status_code == 200 and res.data['id'] == str(req.id)


@pytest.mark.django_db
def test_mechanic_cannot_go_online_before_verification():
    user = User.objects.create_user('+8801811000055')
    c = _client(user)
    assert c.get('/api/v1/providers/me/').status_code == 404
    assert c.post('/api/v1/providers/me/', {'provider_type': 'mechanic'}, format='json').status_code == 201
    res = c.patch('/api/v1/providers/me/', {'is_online': True}, format='json')
    assert res.status_code == 400
    # Customers can no longer list providers' phone numbers and locations
    assert c.get('/api/v1/providers/active/').status_code == 403
