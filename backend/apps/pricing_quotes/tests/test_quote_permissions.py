from decimal import Decimal

import pytest
from django.contrib.gis.geos import Point
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.providers.models import ProviderProfile
from apps.service_requests.models import ServiceRequest


def _client(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


@pytest.fixture
def job(db):
    customer = User.objects.create_user('+8801711000001')
    mech_user = User.objects.create_user('+8801811000001')
    mechanic = ProviderProfile.objects.create(user=mech_user, verification_status='verified')
    req = ServiceRequest.objects.create(customer=customer, assigned_provider=mechanic, status='arrived',
                                        pickup_location=Point(90.39, 23.76, srid=4326), pickup_address='Dhaka')
    return customer, mechanic, req


@pytest.mark.django_db
def test_full_quote_flow(job):
    customer, mechanic, req = job
    mc = _client(mechanic.user)

    res = mc.post('/api/v1/quotes/', {'service_request': str(req.id), 'estimated_labor_cost': '500.00',
                                     'estimated_parts_cost': '250.00', 'status': 'approved'}, format='json')
    assert res.status_code == 201, res.data
    assert res.data['status'] == 'draft'  # client cannot set status
    assert Decimal(res.data['total_amount']) == Decimal('750.00')
    quote_id = res.data['id']

    # Mechanic cannot approve their own quote
    assert mc.post(f'/api/v1/quotes/{quote_id}/approve/').status_code == 403
    # Customer cannot approve a quote that has not been submitted
    assert _client(customer).post(f'/api/v1/quotes/{quote_id}/approve/').status_code == 400

    assert mc.post(f'/api/v1/quotes/{quote_id}/submit/').status_code == 200
    req.refresh_from_db()
    assert req.status == 'awaiting_quote_approval'
    # Submitted quotes are locked
    assert mc.patch(f'/api/v1/quotes/{quote_id}/', {'estimated_labor_cost': '5000'}, format='json').status_code == 400

    assert _client(customer).post(f'/api/v1/quotes/{quote_id}/approve/').status_code == 200
    req.refresh_from_db()
    assert req.status == 'in_progress'
    # Approving twice is refused
    assert _client(customer).post(f'/api/v1/quotes/{quote_id}/approve/').status_code == 400


@pytest.mark.django_db
def test_only_assigned_mechanic_can_quote(job):
    _, _, req = job
    other = ProviderProfile.objects.create(user=User.objects.create_user('+8801811000002'),
                                           verification_status='verified')
    res = _client(other.user).post('/api/v1/quotes/', {'service_request': str(req.id),
                                                       'estimated_labor_cost': '1', 'estimated_parts_cost': '1'},
                                   format='json')
    assert res.status_code == 400
