# Draft text for manuscript Sections V–VI (Results, with before/after correction)

Baseline ("before") = repository commit `8ff7b5d`. "After" = the same commit plus the
corrections described in V-E. Commit the corrected code and cite its hash in the paper.
Raw data and full tables: `before/` and `after/` (`RESULTS.md`, `*.json`).

---

## V. Results

### A. Test Environment

All experiments ran on a single workstation (AMD Ryzen 7 5700X, 8 cores/16 threads, 32 GB RAM,
Windows 11) with PostgreSQL 15.4 and PostGIS 3.3.4 in a Docker Desktop (WSL2) container
(16 vCPU, 15.6 GB visible; `shared_buffers` 128 MB, `work_mem` 4 MB, READ COMMITTED). The
Django 4.2 backend (Python 3.12) ran on the host. All provider, customer and request records
were synthetic and generated from fixed seeds. Only warm-cache conditions were measured.
Results apply to this configuration only.

### B. RQ1: Spatial Candidate-Query Latency

**Workload.**
- Synthetic providers: 70 % clustered around ten hubs, 30 % uniform, inside a 17 × 23 km Dhaka
  bounding box. 85 % are verified and 60 % online.
- Queries: 30 fixed query points, δ = 5 km, top-K = 5.
- Schema: the real table and the GiST index created by the Django migration.
- Samples: 150 client samples per condition. Server time comes from `EXPLAIN (ANALYZE, BUFFERS)`.

**Baseline.** The baseline `auto_dispatch` referenced non-existent model fields and raised on
every call. The exception was suppressed by the view, so no automatic matching took place. The
baseline column below is therefore the filter-then-sort query described in Section III-B.

Table V-1. Median server execution time, ms (p95). "After" = the application's
`find_candidates` path (Section V-E).

| Providers | Eligible cand. | Before: filter-then-sort, JIT on (default) | Before: filter-then-sort, JIT off | After: KNN, JIT on | After: KNN, JIT off |
|---:|---:|---:|---:|---:|---:|
| 1,000 | 90 | 0.32 (0.56) | 0.32 (0.57) | 0.10 (0.13) | 0.10 (0.12) |
| 5,000 | 460 | 1.47 (5.26) | 1.51 (2.73) | 0.14 (3.27) | 0.14 (0.17) |
| 10,000 | 874 | 7.37 (10.26) | 2.97 (5.48) | 5.52 (5.67) | 0.16 (0.21) |
| 50,000 | 4,390 | 85.87 (107.52) | 17.62 (31.36) | 80.98 (83.97) | 0.23 (0.33) |
| 100,000 | 8,878 | 93.83 (191.07) | 38.41 (63.00) | 136.83 (269.28) | 38.46 (50.56) |

**Index without JIT effects.**
- The GiST index was used in every indexed plan.
- Without the index, filter-then-sort took 0.77–65.0 ms (JIT off).
- With the index, filter-then-sort latency still grew with the number of eligible candidates,
  because each one needs an exact distance and a sort.

**JIT dominated once it was triggered.** PostgreSQL's default JIT compilation started once the
planner's cost estimate crossed its threshold. It then added 46–132 ms per query and
accounted for most of the latency: for example, 67.5 ms of the 85.9 ms total at 50,000
providers in the baseline.

**KNN with exact re-ranking.**
- **Speed:** with JIT off, the KNN shortlist read only a handful of index entries. It stayed at
  or below 0.23 ms (median) up to 50,000 providers, against 17.6 ms for filter-then-sort.
- **Exactness:** it returned exactly the same ordered top-5 as the reference query for 30/30
  query points at every population size.
- **At 100,000 providers:** the planner switched to a bitmap scan and the two strategies
  converged (≈ 38 ms).
- **Full ORM path:** including the user prefetch and Python object creation, the median was
  3.1–3.5 ms up to 50,000 providers.

### C. RQ2: Concurrent Offer Acceptance

N ∈ {5, 10, 25, 50, 100} contenders called `DispatchService.accept_offer` at the same time.
Each contender ran in its own thread with its own connection, and a barrier released them
together. There were 30 trials per level, 300 trials and 11,400 attempts per phase.

Table V-2. Competing providers (one offer each, same request).

| N | Before: losers' outcome | Before: latency median / p95 (ms) | After: losers' outcome | After: latency median / p95 (ms) |
|---:|---|---:|---|---:|
| 5 | 120/120 deadlock abort | 2,010 / 3,022 | 120/120 clean "already assigned" | 27 / 33 |
| 10 | 270/270 deadlock abort | 2,015 / 6,024 | 270/270 clean | 36 / 47 |
| 25 | 720/720 deadlock abort | 1,025 / 9,028 | 720/720 clean | 64 / 92 |
| 50 | 1,470/1,470 deadlock abort | 1,040 / 11,027 | 1,470/1,470 clean | 123 / 184 |
| 100 | 2,970/2,970 deadlock abort | 1,071 / 9,126 | 2,970/2,970 clean | 310 / 490 |

**Safety held in both phases.** All 300/300 trials ended with exactly one accepted offer, one
`assigned` event, a consistent `assigned_provider`, and no offers left open.

**Before the fix, liveness failed.**
- **Cause:** the baseline locked the offer first and the request second, while the winner tried
  to expire offers that the losers had already locked. Every loser therefore deadlocked and was
  aborted only after `deadlock_timeout`.
- **Effect:** the view catches only `DispatchConcurrencyError`, so those losers would have
  received HTTP 500.

**After the fix.**
- **Losers:** no deadlocks occurred, and every loser received the intended conflict (HTTP 409).
- **Latency:** p95 at N = 100 fell from 9.1 s to 0.49 s.
- **Trade-off for duplicate taps (N concurrent accepts of one offer):** latency rose from
  22–75 ms to 33–308 ms (median, N = 5…100), because every attempt now queues on the request
  row. Every trial still had exactly one winner.
- **Expired offers:** they are now persisted as `expired`; in the baseline the update was rolled
  back.

### D. RQ3: State-Machine Validation

All 110 ordered pairs over the 11 implemented states were attempted, plus nine misuse
scenarios.

Table V-3.

| Set | Attempts | Before: rejected | After: rejected |
|---|---:|---:|---:|
| Allowed by transition table | 25 | 0 (all applied) | 0 (all applied) |
| Not allowed by table | 85 | **0** | **85** |
| …of which from terminal states | 20 | 0 | 20 |
| Undeclared status value | 1 | 0 (stored) | 1 (rejected; DB constraint also blocks it) |

**Before the fix.**
- `transition_to` only logged a warning for invalid transitions, and skipped even that for
  terminal states.
- An undeclared status string was stored.

**After the fix.**
- Every transition outside the table raises `InvalidTransitionError` and leaves the stored
  status and the event log unchanged.
- The current status is re-read under a row lock, so a stale in-memory copy cannot bypass the
  table.

**Limitations that remain.**
- The table still permits `inspection → in_progress` (skipping quote approval) and
  `in_progress → completed` (completion without payment).
- `transition_to` does not check whether the actor is authorized.
- Four states from Section III-D are not implemented: `accepted`,
  `awaiting_completion_confirmation`, `closed` and `disputed`.

### E. Corrections Applied

1. **Strict state machine.** It rejects transitions outside the table and unknown statuses
   (`force` is an audited operator override). It adds a database `CHECK` constraint on
   `status`. Payment capture no longer rolls back when the job is in an unexpected state; the
   payment is recorded and flagged for reconciliation.
2. **Lock ordering in `accept_offer`.** The service request is locked first, then the offer.
3. **Persistent rejection outcomes.** Rejected and expired outcomes are committed before the
   conflict is raised.
4. **Working candidate search.**
   - `auto_dispatch` uses the model's actual fields.
   - It enforces min(R_p, δ).
   - It ranks with a KNN shortlist (2 × K) from the GiST index, re-ranked by exact spheroidal
     distance.
   - It prefetches users in a separate query so the join does not defeat the KNN plan.

Unit tests: 120 tests cover the state machine, dispatch concurrency and auto-dispatch, and all
pass. The full suite has 130 tests; one financial-ledger test fails identically on the baseline
commit and is unrelated to these changes.

### F. RQ4

Offline synchronization was not evaluated; it requires instrumented devices and network
impairment.

## VI. Discussion additions (suggested)

- **Running the evaluation found defects that design review and earlier claims had missed.**
  The baseline's "concurrency-safe" assignment was safe but not live, and its state machine
  validated nothing. This supports the paper's emphasis on reproducible evaluation over
  asserted properties.
- **Deployment recommendation:** disable JIT for the application's OLTP connections
  (`OPTIONS: {"options": "-c jit=off"}`). In these tests JIT inflated the KNN query from 0.23 ms
  to 81 ms at 50,000 providers.
- **Threats to validity:**
  - The data are synthetic and the cache was warm.
  - Everything ran on a single host, with the client on the same machine.
  - Docker Desktop virtualization adds overhead.
  - The duplicate-tap latency trade-off may matter for very large contention spikes.
