# Evaluation harness (paper Section IV)

Reproducible scripts for RQ1–RQ3 of the Amader Mechanic manuscript. Every script runs the
**real backend code / schema** against PostgreSQL + PostGIS and writes raw samples plus an
environment record (PostgreSQL/PostGIS versions, settings, git commit) to `results/<phase>/`,
where the phase is `$env:BENCH_PHASE` (default `after`). `results/before/` holds the baseline
measurements of commit `8ff7b5d`; `results/after/` holds the measurements after the fixes.

All data are **synthetic** (fixed random seeds). Nothing here is real provider telemetry.

| Script | Research question | Database |
|---|---|---|
| `rq1_spatial_latency.py` | RQ1 – candidate-query latency vs. provider count, GiST vs. no index, JIT on/off, filter-then-sort vs. KNN | `amader_bench` |
| `rq1b_dispatch_query.py` | RQ1 – the application's own candidate query (`DispatchService.find_candidates`), JIT on/off, exactness vs. reference SQL | `amader_bench` |
| `rq1_knn_equivalence.py` | RQ1 – KNN SQL returns the same top-K as filter-then-sort | `amader_bench` |
| `rq2_concurrent_acceptance.py` | RQ2 – single winner under 5–100 concurrent accepts (`DispatchService.accept_offer`) | `amader_bench_rq2` |
| `rq3_state_machine.py` | RQ3 – rejection of invalid transitions (`RequestStateMachine.transition_to`) | `amader_bench_rq3` |

RQ4 (mobile offline synchronization) needs physical devices and network impairment and is not covered here.

## Reproduce

```powershell
docker compose -f ..\infra\docker\docker-compose.yml up -d db
docker exec roadside_postgis psql -U postgres -c "ALTER SYSTEM SET max_connections = 250;"
docker restart roadside_postgis
docker exec roadside_postgis psql -U postgres -c "CREATE DATABASE amader_bench;" -c "CREATE DATABASE amader_bench_rq2;" -c "CREATE DATABASE amader_bench_rq3;"
```

Then, from `backend/`, for each database: `$env:POSTGRES_DB="amader_bench"; venv\Scripts\python.exe manage.py migrate`, and run:

```powershell
venv\Scripts\python.exe benchmarks\rq1_spatial_latency.py
$env:POSTGRES_DB="amader_bench_rq2"; venv\Scripts\python.exe benchmarks\rq2_concurrent_acceptance.py
$env:POSTGRES_DB="amader_bench_rq3"; venv\Scripts\python.exe benchmarks\rq3_state_machine.py
$env:POSTGRES_DB="amader_bench"; venv\Scripts\python.exe benchmarks\rq1b_dispatch_query.py
venv\Scripts\python.exe benchmarks\make_report.py
```

Run the scripts one at a time: RQ1 truncates `accounts_user` in its database, and concurrent
runs on the same server distort latency. `max_connections` is raised because RQ2 opens up to
100 simultaneous connections. Never point these scripts at a database that holds real data.
