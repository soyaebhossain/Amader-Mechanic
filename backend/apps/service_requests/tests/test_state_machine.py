import itertools

import pytest
from django.contrib.gis.geos import Point
from django.db import IntegrityError, transaction

from apps.accounts.models import User
from apps.service_requests.models import ServiceRequest
from apps.service_requests.services.state_machine import InvalidTransitionError, RequestStateMachine

STATES = list(RequestStateMachine.ALLOWED_TRANSITIONS)
_phone = itertools.count(1)


@pytest.fixture
def make_request(db):
    customer = User.objects.create(phone_number="+8801700099999", full_name="Customer")

    def _make(status):
        return ServiceRequest.objects.create(
            customer=customer, status=status,
            pickup_location=Point(90.41, 23.81, srid=4326), pickup_address="Dhaka",
        )
    return _make


@pytest.mark.parametrize("from_status,to_status", [
    (a, b) for a, b in itertools.permutations(STATES, 2) if b in RequestStateMachine.ALLOWED_TRANSITIONS[a]
])
def test_allowed_transitions_persist_and_log_event(make_request, from_status, to_status):
    req = make_request(from_status)
    RequestStateMachine.transition_to(req, to_status, reason="test")
    req.refresh_from_db()
    assert req.status == to_status
    assert req.status_events.filter(from_status=from_status, to_status=to_status).count() == 1


@pytest.mark.parametrize("from_status,to_status", [
    (a, b) for a, b in itertools.permutations(STATES, 2) if b not in RequestStateMachine.ALLOWED_TRANSITIONS[a]
])
def test_disallowed_transitions_are_rejected_and_not_persisted(make_request, from_status, to_status):
    req = make_request(from_status)
    with pytest.raises(InvalidTransitionError):
        RequestStateMachine.transition_to(req, to_status)
    req.refresh_from_db()
    assert req.status == from_status
    assert req.status_events.count() == 0


@pytest.mark.parametrize("terminal", sorted(RequestStateMachine.TERMINAL_STATES))
def test_terminal_states_cannot_be_left(make_request, terminal):
    req = make_request(terminal)
    for target in STATES:
        if target == terminal:
            continue
        with pytest.raises(InvalidTransitionError):
            RequestStateMachine.transition_to(req, target)
    req.refresh_from_db()
    assert req.status == terminal


def test_unknown_status_rejected_even_when_forced(make_request):
    req = make_request("assigned")
    with pytest.raises(InvalidTransitionError):
        RequestStateMachine.transition_to(req, "totally_made_up_status", force=True)
    req.refresh_from_db()
    assert req.status == "assigned"


def test_database_rejects_undeclared_status(make_request):
    req = make_request("assigned")
    with pytest.raises(IntegrityError), transaction.atomic():
        ServiceRequest.objects.filter(pk=req.pk).update(status="totally_made_up_status")


def test_stale_instance_cannot_skip_states(make_request):
    """The check uses the persisted status, not a stale in-memory copy."""
    req = make_request("completed")
    stale = ServiceRequest.objects.get(pk=req.pk)
    stale.status = "in_progress"  # in-memory only; DB still says completed
    with pytest.raises(InvalidTransitionError):
        RequestStateMachine.transition_to(stale, "awaiting_payment")
    req.refresh_from_db()
    assert req.status == "completed"


def test_forced_transition_is_recorded(make_request):
    req = make_request("completed")
    RequestStateMachine.transition_to(req, "cancelled", reason="refund approved by ops", force=True)
    req.refresh_from_db()
    assert req.status == "cancelled"
    assert req.status_events.get().reason.startswith("[FORCED]")
