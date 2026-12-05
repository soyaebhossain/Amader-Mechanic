import re

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User


def _sent_code(sms_outbox):
    message = sms_outbox.call_args.kwargs['message']
    return re.search(r'(\d{6})', message).group(1)


@pytest.mark.django_db
def test_otp_login_creates_user_and_returns_tokens(sms_outbox):
    client = APIClient()
    res = client.post('/api/v1/accounts/otp/request/', {'phone_number': '01711-223344'}, format='json')
    assert res.status_code == 200, res.data
    assert res.data['phone_number'] == '+8801711223344'
    assert 'debug_otp' not in res.data  # never leaked outside debug mode
    assert sms_outbox.call_args.kwargs['phone'] == '+8801711223344'

    res = client.post('/api/v1/accounts/otp/verify/', {
        'phone_number': '+8801711223344', 'otp': _sent_code(sms_outbox), 'full_name': 'তানভীর'}, format='json')
    assert res.status_code == 200, res.data
    assert res.data['is_new_user'] is True
    assert res.data['user']['full_name'] == 'তানভীর'
    user = User.objects.get(phone_number='+8801711223344')
    assert not user.has_usable_password()

    client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")
    me = client.get('/api/v1/accounts/profile/')
    assert me.status_code == 200
    assert me.data['phone_number'] == '+8801711223344'

    refreshed = APIClient().post('/api/v1/accounts/token/refresh/', {'refresh': res.data['refresh']}, format='json')
    assert refreshed.status_code == 200
    assert 'access' in refreshed.data


@pytest.mark.django_db
def test_otp_code_is_single_use_and_wrong_codes_are_limited(sms_outbox):
    client = APIClient()
    client.post('/api/v1/accounts/otp/request/', {'phone_number': '01811000000'}, format='json')
    code = _sent_code(sms_outbox)
    wrong = '000000' if code != '000000' else '111111'

    for _ in range(4):
        assert client.post('/api/v1/accounts/otp/verify/',
                           {'phone_number': '01811000000', 'otp': wrong}, format='json').status_code == 400
    # 5th wrong attempt burns the code, so even the right code no longer works
    client.post('/api/v1/accounts/otp/verify/', {'phone_number': '01811000000', 'otp': wrong}, format='json')
    res = client.post('/api/v1/accounts/otp/verify/', {'phone_number': '01811000000', 'otp': code}, format='json')
    assert res.status_code == 400


@pytest.mark.django_db
def test_otp_resend_cooldown_and_invalid_number(sms_outbox):
    client = APIClient()
    assert client.post('/api/v1/accounts/otp/request/', {'phone_number': '01911000000'}, format='json').status_code == 200
    assert client.post('/api/v1/accounts/otp/request/', {'phone_number': '01911000000'}, format='json').status_code == 400
    assert client.post('/api/v1/accounts/otp/request/', {'phone_number': '12345'}, format='json').status_code == 400


@pytest.mark.django_db
def test_profile_update_cannot_change_phone_or_privileges():
    user = User.objects.create_user('+8801711000009')
    client = APIClient()
    client.force_authenticate(user)
    res = client.patch('/api/v1/accounts/profile/', {
        'phone_number': '+8801999999999', 'is_staff': True, 'is_active': False, 'full_name': 'নতুন নাম'}, format='json')
    assert res.status_code == 200
    user.refresh_from_db()
    assert user.phone_number == '+8801711000009'
    assert user.is_staff is False and user.is_active is True
    assert user.full_name == 'নতুন নাম'


@pytest.mark.django_db
def test_api_requires_authentication_by_default():
    assert APIClient().get('/api/v1/service-requests/').status_code == 401
