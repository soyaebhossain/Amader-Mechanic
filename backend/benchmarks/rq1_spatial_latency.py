"""RQ1: spatial candidate-query latency vs. provider population, with and without the GiST index.

Runs against the real Django schema (accounts_user + providers_providerprofile, including the
GiST index Django's migration creates on current_location). Provider rows are SYNTHETIC,
generated from a fixed seed; they are not real provider telemetry.

Candidate query = the paper's M(q): verified, online providers within min(R_p, delta) of q,
ranked by geodesic distance, top K (dispatch_service.auto_dispatch takes the top 5).

Usage (from backend/):  venv/Scripts/python.exe benchmarks/rq1_spatial_latency.py
"""
import io
import json
import math
import random
import time
import uuid

from common import environment_record, setup_django, summarize, write_json

SEED = 20261207
SIZES = [1_000, 5_000, 10_000, 50_000, 100_000]
N_QUERY_POINTS = 30
PASSES = 5            # timed passes over the 30 query points -> 150 samples per condition
WARMUP = 10
DELTA_M = 5_000       # configurable search radius delta (metres)
TOP_K = 5
INDEX_NAME = "providers_providerprofile_current_location_4d4f0520_id"

# Dhaka metropolitan bounding box (approx.) and synthetic service hubs
LON_MIN, LON_MAX = 90.33, 90.50
LAT_MIN, LAT_MAX = 23.69, 23.90
HUB_SIGMA_DEG = 0.0135  # ~1.5 km
CLUSTERED_SHARE = 0.70
P_VERIFIED = 0.85
P_ONLINE = 0.60
RADII_KM = [5, 8, 10, 15]

QPOINT = "ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326)::geography"
ELIGIBILITY = f"""
WHERE p.verification_status = 'verified'
  AND p.is_online
  AND ST_DWithin(p.current_location, {QPOINT}, {DELTA_M})
  AND ST_DWithin(p.current_location, {QPOINT}, p.service_radius_km * 1000)"""

# Variant A (as described in the paper): filter all eligible rows, then sort by exact distance.
CANDIDATE_SQL = f"""
SELECT p.id, ST_Distance(p.current_location, {QPOINT}) AS dist_m
FROM providers_providerprofile p{ELIGIBILITY}
ORDER BY dist_m
LIMIT {TOP_K}"""

# Variant B (ablation): index-assisted KNN ordering with the <-> operator.
KNN_SQL = f"""
SELECT p.id, ST_Distance(p.current_location, {QPOINT}) AS dist_m
FROM providers_providerprofile p{ELIGIBILITY}
ORDER BY p.current_location <-> {QPOINT}
LIMIT {TOP_K}"""

COUNT_SQL = f"SELECT count(*) FROM providers_providerprofile p{ELIGIBILITY}"


def generate_providers(n, rng):
    hubs = [(rng.uniform(LON_MIN + 0.02, LON_MAX - 0.02), rng.uniform(LAT_MIN + 0.02, LAT_MAX - 0.02)) for _ in range(10)]
    rows = []
    for i in range(n):
        if rng.random() < CLUSTERED_SHARE:
            hx, hy = hubs[rng.randrange(len(hubs))]
            lon = min(max(rng.gauss(hx, HUB_SIGMA_DEG), LON_MIN), LON_MAX)
            lat = min(max(rng.gauss(hy, HUB_SIGMA_DEG), LAT_MIN), LAT_MAX)
        else:
            lon, lat = rng.uniform(LON_MIN, LON_MAX), rng.uniform(LAT_MIN, LAT_MAX)
        rows.append({
            "user_id": str(uuid.UUID(int=rng.getrandbits(128), version=4)),
            "id": str(uuid.UUID(int=rng.getrandbits(128), version=4)),
            "phone": f"+88019{i:08d}",
            "verified": rng.random() < P_VERIFIED,
            "online": rng.random() < P_ONLINE,
            "radius": rng.choice(RADII_KM),
            "lon": lon,
            "lat": lat,
        })
    return hubs, rows


def load(cur, rows):
    cur.execute("TRUNCATE accounts_user CASCADE")
    users, profiles = io.StringIO(), io.StringIO()
    for r in rows:
        users.write(f"{r['user_id']}\t!\tf\t{r['phone']}\tSynthetic Provider\tbn-BD\tt\tf\tnow\n")
        status = "verified" if r["verified"] else "pending"
        profiles.write(
            f"{r['id']}\t{r['user_id']}\tmechanic\t{status}\t{'t' if r['online'] else 'f'}\t"
            f"SRID=4326;POINT({r['lon']:.7f} {r['lat']:.7f})\t{r['radius']}\t5.00\n"
        )
    users.seek(0)
    profiles.seek(0)
    cur.copy_expert(
        "COPY accounts_user (id, password, is_superuser, phone_number, full_name, preferred_language, is_active, is_staff, created_at) FROM STDIN",
        users,
    )
    cur.copy_expert(
        "COPY providers_providerprofile (id, user_id, provider_type, verification_status, is_online, current_location, service_radius_km, rating) FROM STDIN",
        profiles,
    )


def plan_nodes(plan):
    out = [f"{plan['Node Type']}" + (f" using {plan['Index Name']}" if plan.get("Index Name") else "")]
    for child in plan.get("Plans", []):
        out.extend(plan_nodes(child))
    return out


def run_condition(cur, points, sql, jit):
    cur.execute(f"SET jit = {'on' if jit else 'off'}")
    points = [{"lon": lon, "lat": lat} for lon, lat in points]
    for i in range(WARMUP):
        cur.execute(sql, points[i % len(points)])
        cur.fetchall()
    client_ms = []
    for _ in range(PASSES):
        for pt in points:
            t0 = time.perf_counter_ns()
            cur.execute(sql, pt)
            cur.fetchall()
            client_ms.append((time.perf_counter_ns() - t0) / 1e6)
    server_ms, planning_ms, shared_hit, shared_read, nodes = [], [], [], [], None
    for pt in points:
        cur.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + sql, pt)
        raw = cur.fetchone()[0]
        doc = (json.loads(raw) if isinstance(raw, str) else raw)[0]
        server_ms.append(doc["Execution Time"])
        planning_ms.append(doc["Planning Time"])
        shared_hit.append(doc["Plan"].get("Shared Hit Blocks", 0))
        shared_read.append(doc["Plan"].get("Shared Read Blocks", 0))
        if nodes is None:
            nodes = plan_nodes(doc["Plan"])
            example_plan = doc
    counts = []
    for pt in points:
        cur.execute(COUNT_SQL, pt)
        counts.append(cur.fetchone()[0])
    return {
        "client_roundtrip_ms": summarize(client_ms),
        "server_execution_ms": summarize(server_ms),
        "planning_ms": summarize(planning_ms),
        "shared_hit_blocks": summarize(shared_hit),
        "shared_read_blocks": summarize(shared_read),
        "eligible_candidates_per_query": summarize(counts),
        "plan_nodes": nodes,
        "jit_ms_example": (example_plan.get("JIT") or {}).get("Timing", {}).get("Total"),
        "example_plan": example_plan,
        "raw_client_roundtrip_ms": client_ms,
        "raw_server_execution_ms": server_ms,
    }


def main():
    setup_django()
    from django.db import connection

    rng = random.Random(SEED)
    hubs, all_rows = generate_providers(max(SIZES), rng)
    qrng = random.Random(SEED + 1)
    points = [(qrng.uniform(LON_MIN, LON_MAX), qrng.uniform(LAT_MIN, LAT_MAX)) for _ in range(N_QUERY_POINTS)]

    connection.ensure_connection()
    raw = connection.connection
    raw.autocommit = True
    cur = raw.cursor()
    results = {
        "experiment": "RQ1 spatial candidate-query latency",
        "environment": environment_record(cur),
        "parameters": {
            "seed": SEED, "sizes": SIZES, "query_points": N_QUERY_POINTS, "passes": PASSES,
            "warmup_queries": WARMUP, "delta_m": DELTA_M, "top_k": TOP_K, "bbox": [LON_MIN, LAT_MIN, LON_MAX, LAT_MAX],
            "hubs": hubs, "hub_sigma_deg": HUB_SIGMA_DEG, "clustered_share": CLUSTERED_SHARE,
            "p_verified": P_VERIFIED, "p_online": P_ONLINE, "radii_km": RADII_KM,
            "cache_condition": "warm (cold-cache runs not performed: OS page cache inside Docker Desktop VM was not dropped)",
            "data_label": "SYNTHETIC providers, not real telemetry",
        },
        "query_points": points,
        "sql": {"filter_then_sort": CANDIDATE_SQL.strip(), "knn": KNN_SQL.strip()},
        "conditions": [],
    }

    for n in SIZES:
        print(f"[RQ1] loading {n} synthetic providers ...", flush=True)
        load(cur, all_rows[:n])
        cur.execute("VACUUM ANALYZE accounts_user")
        cur.execute("VACUUM ANALYZE providers_providerprofile")

        def record(label, sql, index, jit):
            print(f"[RQ1] n={n} {label} index={index} jit={'on' if jit else 'off'}", flush=True)
            c = run_condition(cur, points, sql, jit)
            c.update({"providers": n, "query": label, "index": index, "jit": jit})
            results["conditions"].append(c)
            print(
                f"    server median {c['server_execution_ms']['median']:.3f} ms p95 {c['server_execution_ms']['p95']:.3f} "
                f"| client median {c['client_roundtrip_ms']['median']:.3f} ms | jit {c['jit_ms_example']} | plan {c['plan_nodes']}",
                flush=True,
            )

        record("filter_then_sort", CANDIDATE_SQL, "gist", True)   # PostgreSQL default (jit=on)
        record("filter_then_sort", CANDIDATE_SQL, "gist", False)
        record("knn", KNN_SQL, "gist", False)

        cur.execute(f"DROP INDEX {INDEX_NAME}")
        cur.execute("ANALYZE providers_providerprofile")
        record("filter_then_sort", CANDIDATE_SQL, "none", True)
        record("filter_then_sort", CANDIDATE_SQL, "none", False)
        cur.execute(f"CREATE INDEX {INDEX_NAME} ON providers_providerprofile USING gist (current_location)")
        cur.execute("ANALYZE providers_providerprofile")

    cur.execute("TRUNCATE accounts_user CASCADE")
    write_json("rq1_spatial_latency.json", results)


if __name__ == "__main__":
    main()
