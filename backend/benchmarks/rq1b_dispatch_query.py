"""RQ1b: latency of the candidate query the application actually runs (DispatchService.find_candidates).

Uses the same seeded synthetic providers and query points as rq1_spatial_latency.py, with
search radius delta = 5 km and top-5, and checks that the ORM result equals the reference
filter-then-sort SQL. Measured with PostgreSQL's default jit=on and with jit=off.

Usage (from backend/):  venv/Scripts/python.exe benchmarks/rq1b_dispatch_query.py
"""
import json
import random
import time

from common import environment_record, setup_django, summarize, write_json
import rq1_spatial_latency as rq1


def main():
    setup_django()
    from django.contrib.gis.geos import Point
    from django.db import connection

    from apps.dispatch.services.dispatch_service import DispatchService

    _, rows = rq1.generate_providers(max(rq1.SIZES), random.Random(rq1.SEED))
    qrng = random.Random(rq1.SEED + 1)
    points = [(qrng.uniform(rq1.LON_MIN, rq1.LON_MAX), qrng.uniform(rq1.LAT_MIN, rq1.LAT_MAX))
              for _ in range(rq1.N_QUERY_POINTS)]
    delta_km = rq1.DELTA_M / 1000

    connection.ensure_connection()
    cur = connection.cursor()
    results = {
        "experiment": "RQ1b application candidate query (DispatchService.find_candidates)",
        "environment": environment_record(cur),
        "parameters": {"seed": rq1.SEED, "sizes": rq1.SIZES, "query_points": len(points), "passes": rq1.PASSES,
                       "warmup_queries": rq1.WARMUP, "delta_km": delta_km, "top_k": DispatchService.MAX_OFFERS,
                       "knn_overfetch": DispatchService.KNN_OVERFETCH, "data_label": "SYNTHETIC providers, not real telemetry", "cache_condition": "warm"},
        "conditions": [],
    }

    def qs_for(lon, lat):  # the full application path: KNN shortlist + exact re-rank + user prefetch
        return DispatchService.find_candidates(Point(lon, lat, srid=4326), delta_km)

    def shortlist_qs(lon, lat):  # the SQL statement the application sends, for EXPLAIN
        return DispatchService.candidate_shortlist_queryset(
            Point(lon, lat, srid=4326), delta_km, DispatchService.MAX_OFFERS * DispatchService.KNN_OVERFETCH)

    results["orm_sql_example"] = str(shortlist_qs(*points[0]).query)

    for n in rq1.SIZES:
        print(f"[RQ1b] loading {n} synthetic providers ...", flush=True)
        with connection.cursor() as c:
            rq1.load(c.cursor, rows[:n])
            c.execute("ANALYZE accounts_user")
            c.execute("ANALYZE providers_providerprofile")

        matches = 0
        with connection.cursor() as c:
            for lon, lat in points:
                c.execute(rq1.CANDIDATE_SQL, {"lon": lon, "lat": lat})
                ref = [r[0] for r in c.fetchall()]
                got = [p.id for p in qs_for(lon, lat)]
                matches += ref == got

        for jit in (True, False):
            with connection.cursor() as c:
                c.execute(f"SET jit = {'on' if jit else 'off'}")
            for i in range(rq1.WARMUP):
                list(qs_for(*points[i % len(points)]))
            client_ms = []
            for _ in range(rq1.PASSES):
                for lon, lat in points:
                    t0 = time.perf_counter_ns()
                    list(qs_for(lon, lat))  # full ORM path incl. model instantiation + select_related user
                    client_ms.append((time.perf_counter_ns() - t0) / 1e6)
            server_ms, jit_ms, nodes = [], [], None
            for lon, lat in points:
                raw = shortlist_qs(lon, lat).explain(analyze=True, buffers=True, format="json")
                doc = json.loads(raw)[0]
                server_ms.append(doc["Execution Time"])
                jit_ms.append((doc.get("JIT") or {}).get("Timing", {}).get("Total", 0.0))
                if nodes is None:
                    nodes = rq1.plan_nodes(doc["Plan"])
            row = {"providers": n, "jit": jit, "orm_matches_reference_top_k": matches,
                   "orm_roundtrip_ms": summarize(client_ms), "server_execution_ms": summarize(server_ms),
                   "jit_ms": summarize(jit_ms), "plan_nodes": nodes,
                   "raw_orm_roundtrip_ms": client_ms, "raw_server_execution_ms": server_ms}
            results["conditions"].append(row)
            print(f"    jit={'on ' if jit else 'off'} server median {row['server_execution_ms']['median']:.3f} ms "
                  f"p95 {row['server_execution_ms']['p95']:.3f} | ORM median {row['orm_roundtrip_ms']['median']:.3f} ms "
                  f"p95 {row['orm_roundtrip_ms']['p95']:.3f} | matches {matches}/{len(points)} | plan {nodes}", flush=True)
        with connection.cursor() as c:
            c.execute("SET jit = on")

    with connection.cursor() as c:
        c.execute("TRUNCATE accounts_user CASCADE")
    write_json("rq1b_dispatch_query.json", results)


if __name__ == "__main__":
    main()
