"""RQ3: does RequestStateMachine reject invalid transitions (incl. terminal states)?

Exhaustively tries every ordered pair (from, to), from != to, over the states the implementation
declares, plus the paper's targeted misuse scenarios. For each attempt it records whether the call
raised and whether the stored status changed. A transition is counted as REJECTED only if the call
raised AND the persisted status is unchanged.

Usage (from backend/):  POSTGRES_DB=amader_bench_rq3 venv/Scripts/python.exe benchmarks/rq3_state_machine.py
"""
import itertools
import os

os.environ.setdefault("POSTGRES_DB", "amader_bench_rq3")

from common import environment_record, setup_django, write_json

PAPER_CANONICAL_STATES = [
    "requested", "matching", "assigned", "accepted", "en_route", "arrived", "inspection",
    "awaiting_quote_approval", "in_progress", "awaiting_completion_confirmation", "completed",
    "awaiting_payment", "closed", "cancelled", "disputed",
]
TERMINAL = {"completed", "cancelled"}
_phone = itertools.count(1)


def main():
    setup_django()
    import logging

    logging.disable(logging.WARNING)
    from django.contrib.gis.geos import Point
    from django.db import connection

    from apps.accounts.models import User
    from apps.service_requests.models import ServiceRequest
    from apps.service_requests.services.state_machine import RequestStateMachine

    with connection.cursor() as cur:
        env = environment_record(cur)

    customer = User.objects.create(phone_number=f"+8801{next(_phone):010d}", full_name="Synthetic Customer")
    provider_user = User.objects.create(phone_number=f"+8801{next(_phone):010d}", full_name="Synthetic Provider")
    stranger = User.objects.create(phone_number=f"+8801{next(_phone):010d}", full_name="Unrelated User")

    def attempt(from_status, to_status, actor=None):
        req = ServiceRequest.objects.create(customer=customer, status=from_status,
                                            pickup_location=Point(90.41, 23.81, srid=4326), pickup_address="x")
        raised, error = False, None
        try:
            RequestStateMachine.transition_to(req, to_status, actor=actor, reason="RQ3 probe")
        except Exception as exc:  # noqa: BLE001
            raised, error = True, f"{type(exc).__name__}: {exc}"[:160]
        req.refresh_from_db()
        changed = req.status != from_status
        return {"from": from_status, "to": to_status, "raised": raised, "error": error,
                "persisted_status": req.status, "status_changed": changed,
                "events_written": req.status_events.count(), "rejected": raised and not changed}

    table = RequestStateMachine.ALLOWED_TRANSITIONS
    states = list(table.keys())
    model_states = [s for s, _ in ServiceRequest.STATUS_CHOICES]
    pairs = []
    for a, b in itertools.permutations(states, 2):
        r = attempt(a, b)
        r["allowed_by_table"] = b in table[a]
        r["from_terminal"] = a in TERMINAL
        pairs.append(r)

    valid = [p for p in pairs if p["allowed_by_table"]]
    invalid = [p for p in pairs if not p["allowed_by_table"]]
    invalid_terminal = [p for p in invalid if p["from_terminal"]]
    invalid_nonterminal = [p for p in invalid if not p["from_terminal"]]

    scenarios = {
        "modify_terminal_completed_to_in_progress": attempt("completed", "in_progress"),
        "modify_terminal_cancelled_to_assigned": attempt("cancelled", "assigned"),
        "skip_quote_approval_inspection_to_in_progress": attempt("inspection", "in_progress"),
        "skip_quote_approval_arrived_to_in_progress": attempt("arrived", "in_progress"),
        "complete_without_payment_in_progress_to_completed": attempt("in_progress", "completed"),
        "jump_requested_to_completed": attempt("requested", "completed"),
        "unauthorized_actor_stranger_marks_en_route": attempt("assigned", "en_route", actor=stranger),
        "customer_actor_marks_provider_arrived": attempt("en_route", "arrived", actor=customer),
        "undeclared_status_value": attempt("assigned", "totally_made_up_status"),
    }
    for name in scenarios:
        scenarios[name]["allowed_by_table"] = scenarios[name]["to"] in table.get(scenarios[name]["from"], [])

    def rate(rows):
        return {"attempts": len(rows), "rejected": sum(r["rejected"] for r in rows),
                "accepted_and_persisted": sum(r["status_changed"] and not r["raised"] for r in rows)}

    results = {
        "experiment": "RQ3 state-machine transition validation",
        "environment": env,
        "implementation_states": states,
        "model_status_choices": model_states,
        "paper_canonical_states": PAPER_CANONICAL_STATES,
        "paper_states_missing_in_code": [s for s in PAPER_CANONICAL_STATES if s not in states],
        "code_states_missing_in_paper": [s for s in states if s not in PAPER_CANONICAL_STATES],
        "allowed_transitions_table": table,
        "summary": {
            "ordered_pairs_tested": len(pairs),
            "valid_by_table": rate(valid),
            "invalid_by_table": rate(invalid),
            "invalid_from_terminal_states": rate(invalid_terminal),
            "invalid_from_non_terminal_states": rate(invalid_nonterminal),
        },
        "scenarios": scenarios,
        "pairs": pairs,
    }
    s = results["summary"]
    print(f"[RQ3] pairs tested: {s['ordered_pairs_tested']}")
    for k in ("valid_by_table", "invalid_by_table", "invalid_from_terminal_states", "invalid_from_non_terminal_states"):
        print(f"      {k:34s} {s[k]}")
    for name, r in scenarios.items():
        print(f"      {name:52s} table_allows={r['allowed_by_table']!s:5s} raised={r['raised']!s:5s} persisted={r['persisted_status']}")
    print("[RQ3] paper states missing in code:", results["paper_states_missing_in_code"])
    write_json("rq3_state_machine.json", results)


if __name__ == "__main__":
    main()
