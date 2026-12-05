import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.providers.models import ProviderProfile


@pytest.mark.django_db
def test_staff_endpoints_are_staff_only_and_verify_provider():
    customer = User.objects.create_user('+8801711000001')
    staff = User.objects.create_user('+8801711000002', is_staff=True)
    pending = ProviderProfile.objects.create(user=User.objects.create_user('+8801811000001'))

    c = APIClient()
    c.force_authenticate(customer)
    assert c.get('/api/v1/backoffice/overview/').status_code == 403
    assert c.post(f'/api/v1/providers/{pending.id}/verify/', {'verification_status': 'verified'}).status_code == 403

    s = APIClient()
    s.force_authenticate(staff)
    res = s.get('/api/v1/backoffice/overview/')
    assert res.status_code == 200 and res.data['pending_kyc'] == 1
    assert s.get('/api/v1/backoffice/ledger/').status_code == 200
    assert s.get('/api/v1/providers/?verification_status=pending').data[0]['id'] == str(pending.id)

    res = s.post(f'/api/v1/providers/{pending.id}/verify/', {'verification_status': 'verified'}, format='json')
    assert res.status_code == 200
    pending.refresh_from_db()
    assert pending.verification_status == 'verified'


@pytest.mark.django_db
def test_healthcheck():
    assert APIClient().get('/healthz/').status_code == 200
