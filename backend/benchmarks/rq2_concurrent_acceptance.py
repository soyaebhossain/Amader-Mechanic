"""RQ2: does DispatchService.accept_offer prevent more than one active assignment under concurrency?

Exercises the real service code (apps.dispatch.services.dispatch_service) against PostgreSQL.
Each contender runs in its own thread with its own database connection; a barrier releases
all contenders at once.

Scenario A (competing providers): N providers each hold an offer for the same request and accept.
Scenario B (duplicate tap):       N concurrent accepts of the same offer by the same provider.

Usage (from backend/):  POSTGRES_DB=amader_bench_rq2 venv/Scripts/python.exe benchmarks/rq2_concurrent_acceptance.py
"""
import itertools
import os
import threading
import time
from datetime import timedelta

os.environ.setdefault("POSTGRES_DB", "amader_bench_rq2")

from common import environment_record, setup_django, summarize, write_json

LEVELS = [5, 10, 25, 50, 100]
TRIALS = 30
_phone = itertools.count(1)


def phone():
    return f"+8801{next(_phone):010d}"


def classify(exc):
    if exc is None:
        return "accepted"
    msg = str(exc)
    name = type(exc).__name__
    if name == "DispatchConcurrencyError":
        if "already assigned" in msg:
            return "rejected:already_assigned"
        if "already in state" in msg:
            return "rejected:offer_not_open"
        if "expired" in msg:
            return "rejected:expired"
        return "rejected:other"
    if "deadlock" in msg.lower():
        return "error:deadlock"
    if "could not serialize" in msg.lower():
        return "error:serialization"
    return f"error:{name}"


def run_trial(n, scenario):
    from django.contrib.gis.geos import Point
    from django.db import connection
    from django.utils import timezone

    from apps.accounts.models import User
    from apps.dispatch.models import DispatchOffer
    from apps.dispatch.services.dispatch_service import DispatchService
    from apps.providers.models import ProviderProfile
    from apps.service_requests.models import ServiceRequest

    customer = User.objects.create(phone_number=phone(), full_name="Synthetic Customer")
    req = ServiceRequest.objects.create(
        customer=customer, status="matching",
        pickup_location=Point(90.4125, 23.8103, srid=4326), pickup_address="Synthetic, Dhaka",
    )
    n_providers = n if scenario == "competing_providers" else 1
    providers = []
    for _ in range(n_providers):
        u = User.objects.create(phone_number=phone(), full_name="Synthetic Provider")
        providers.append(ProviderProfile.objects.create(user=u, verification_status="verified", is_online=True))
    expires = timezone.now() + timedelta(minutes=5)
    offers = [DispatchOffer.objects.create(service_request=req, provider=p, expires_at=expires) for p in providers]

    if scenario == "competing_providers":
        jobs = list(zip(offers, providers))
    else:
        jobs = [(offers[0], providers[0])] * n

    barrier = threading.Barrier(n)
    outcomes = [None] * n

    def contender(i, offer, provider):
        try:
            connection.ensure_connection()  # open this thread's own connection before the start line
            barrier.wait()
            t0 = time.perf_counter_ns()
            exc = None
            try:
                DispatchService.accept_offer(offer.id, provider=provider)
            except Exception as e:  # noqa: BLE001 - every failure mode is data here
                exc = e
            outcomes[i] = {"outcome": classify(exc), "latency_ms": (time.perf_counter_ns() - t0) / 1e6,
                           "detail": None if exc is None else str(exc)[:160]}
        finally:
            connection.close()

    threads = [threading.Thread(target=contender, args=(i, o, p)) for i, (o, p) in enumerate(jobs)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    req.refresh_from_db()
    statuses = list(DispatchOffer.objects.filter(service_request=req).values_list("status", flat=True))
    accepted_offers = DispatchOffer.objects.filter(service_request=req, status="accepted")
    assigned_events = req.status_events.filter(to_status="assigned").count()
    successes = sum(1 for o in outcomes if o["outcome"] == "accepted")
    winner_provider = accepted_offers.first().provider_id if accepted_offers.exists() else None
    consistent = (
        successes == 1
        and accepted_offers.count() == 1
        and assigned_events == 1
        and req.status == "assigned"
        and req.assigned_provider_id == winner_provider
        and statuses.count("offered") == 0
    )
    return {
        "contenders": n,
        "scenario": scenario,
        "successful_claims": successes,
        "accepted_offers_in_db": accepted_offers.count(),
        "assigned_status_events": assigned_events,
        "final_request_status": req.status,
        "offer_status_counts": {s: statuses.count(s) for s in sorted(set(statuses))},
        "consistent": consistent,
        "attempts": outcomes,
    }


def expired_offer_persistence_check():
    """Paper Sec. III.C: an expired outcome must be persisted. accept_offer saves 'expired' and then raises
    inside the same atomic block, so the save is rolled back. This records what actually happens."""
    from django.contrib.gis.geos import Point
    from django.utils import timezone

    from apps.accounts.models import User
    from apps.dispatch.models import DispatchOffer
    from apps.dispatch.services.dispatch_service import DispatchConcurrencyError, DispatchService
    from apps.providers.models import ProviderProfile
    from apps.service_requests.models import ServiceRequest

    customer = User.objects.create(phone_number=phone(), full_name="Synthetic Customer")
    req = ServiceRequest.objects.create(customer=customer, status="matching",
                                        pickup_location=Point(90.41, 23.81, srid=4326), pickup_address="x")
    u = User.objects.create(phone_number=phone(), full_name="Synthetic Provider")
    p = ProviderProfile.objects.create(user=u, verification_status="verified", is_online=True)
    offer = DispatchOffer.objects.create(service_request=req, provider=p, status="offered",
                                         expires_at=timezone.now() - timedelta(seconds=10))
    raised = False
    try:
        DispatchService.accept_offer(offer.id, provider=p)
    except DispatchConcurrencyError:
        raised = True
    offer.refresh_from_db()
    return {"raised": raised, "persisted_status": offer.status, "expected_status": "expired",
            "pass": raised and offer.status == "expired"}


def main():
    setup_django()
    import logging

    logging.disable(logging.WARNING)
    from django.db import connection

    with connection.cursor() as cur:
        env = environment_record(cur)

    results = {
        "experiment": "RQ2 concurrent offer acceptance",
        "environment": env,
        "parameters": {"levels": LEVELS, "trials_per_level": TRIALS,
                       "isolation": "PostgreSQL default (READ COMMITTED)",
                       "client": "one Python thread + one DB connection per contender, threading.Barrier start",
                       "data_label": "SYNTHETIC users/providers/requests"},
        "trials": [],
        "summary": [],
    }
    for scenario in ("competing_providers", "duplicate_tap"):
        for n in LEVELS:
            trials = [run_trial(n, scenario) for _ in range(TRIALS)]
            results["trials"].extend(trials)
            attempts = [a for t in trials for a in t["attempts"]]
            outcome_counts = {}
            for a in attempts:
                outcome_counts[a["outcome"]] = outcome_counts.get(a["outcome"], 0) + 1
            row = {
                "scenario": scenario,
                "contenders": n,
                "trials": TRIALS,
                "attempts": len(attempts),
                "trials_consistent": sum(t["consistent"] for t in trials),
                "trials_with_duplicate_assignment": sum(
                    t["accepted_offers_in_db"] > 1 or t["assigned_status_events"] > 1 or t["successful_claims"] > 1
                    for t in trials),
                "trials_with_no_winner": sum(t["successful_claims"] == 0 for t in trials),
                "outcome_counts": outcome_counts,
                "latency_ms_all": summarize([a["latency_ms"] for a in attempts]),
                "latency_ms_winner": summarize([a["latency_ms"] for a in attempts if a["outcome"] == "accepted"]),
            }
            results["summary"].append(row)
            print(f"[RQ2] {scenario:20s} n={n:3d} consistent {row['trials_consistent']}/{TRIALS} "
                  f"dup {row['trials_with_duplicate_assignment']} outcomes {outcome_counts} "
                  f"p50 {row['latency_ms_all']['median']:.1f} ms p95 {row['latency_ms_all']['p95']:.1f} ms", flush=True)

    results["expired_offer_persistence"] = expired_offer_persistence_check()
    print("[RQ2] expired-offer persistence:", results["expired_offer_persistence"])
    write_json("rq2_concurrent_acceptance.json", results)


if __name__ == "__main__":
    main()
