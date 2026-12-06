"""Checks that the KNN variant of RQ1 returns the same top-K providers as filter-then-sort.

Loads the same seeded synthetic data as rq1_spatial_latency.py (10,000 and 100,000 providers)
and compares both queries' result id lists for all 30 query points.
"""
import random

from common import setup_django, write_json
import rq1_spatial_latency as rq1


def main():
    setup_django()
    from django.db import connection

    _, rows = rq1.generate_providers(max(rq1.SIZES), random.Random(rq1.SEED))
    qrng = random.Random(rq1.SEED + 1)
    points = [{"lon": qrng.uniform(rq1.LON_MIN, rq1.LON_MAX), "lat": qrng.uniform(rq1.LAT_MIN, rq1.LAT_MAX)}
              for _ in range(rq1.N_QUERY_POINTS)]
    connection.ensure_connection()
    raw = connection.connection
    raw.autocommit = True
    cur = raw.cursor()
    out = []
    for n in (10_000, 100_000):
        rq1.load(cur, rows[:n])
        cur.execute("VACUUM ANALYZE providers_providerprofile")
        same_list = same_set = 0
        for pt in points:
            cur.execute(rq1.CANDIDATE_SQL, pt)
            a = [r[0] for r in cur.fetchall()]
            cur.execute(rq1.KNN_SQL, pt)
            b = [r[0] for r in cur.fetchall()]
            same_list += a == b
            same_set += set(a) == set(b)
        out.append({"providers": n, "query_points": len(points), "identical_ordered_top_k": same_list,
                    "identical_top_k_set": same_set})
        print(out[-1])
    cur.execute("TRUNCATE accounts_user CASCADE")
    write_json("rq1_knn_equivalence.json", out)


if __name__ == "__main__":
    main()
