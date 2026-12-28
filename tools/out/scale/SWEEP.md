# Gateway worker-count sweep (feat/scale-check, 2026-11-15)

Single dev box (20 logical CPUs), gateway + Locust generator + Docker Postgres/Redis (isolated `loanloop-scale` stack) all on the same machine. 15 s ramp, then ~60 s measured (`--reset-stats`). Locust ran as master + 2-5 worker processes (`run.py --workers K`). Think time 1-3 s, so rps ~ users/2 until saturation. Reseeded before every run. Pool per worker: DB_POOL_SIZE 20 (+10 overflow) up to N=4, 20 at N=8, 14 at N=12, 10 at N=16 (total conns kept under 350).

Caveats: N=1/2 and the first N=4 levels ran with the startup jobs loop on; N=4 1100+, N>=8 and N=2/300 ran with `JOBS_INTERVAL_S=0` because 8 workers wedged on the unlocked jobs loop at startup (collection_cases row locks, see Findings). CPU columns are sampled over ~6 s at the peak of each run; "% of 1 core" can exceed 100.

| N | users | rps | p50 ms | p95 ms | p99 ms | fail % | machine CPU % | gateway CPU (% of 1 core) | locust CPU (% of 1 core) | Postgres CPU | PG conns | Redis CPU | p95<=200 & 0% fail |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 60 | 29 | 24 | 51 | 170 | 0.00 | 5.1 | 29 | 8 | 4.59% | 20 | 1.06% | yes |
| 1 | 100 | 48 | 27 | 70 | 270 | 0.00 | 7.9 | 48 | 12 | 3.61% | 26 | 1.62% | yes |
| 1 | 140 | 66 | 40 | 160 | 460 | 0.00 | 9.7 | 61 | 26 | 3.46% | 26 | 1.80% | yes |
| 1 | 180 | 80 | 110 | 530 | 770 | 0.00 | 12.0 | 84 | 24 | 4.76% | 26 | 1.93% | no |
| 2 | 150 | 71 | 26 | 62 | 110 | 0.00 | 16.8 | 88 | 24 | 5.95% | 34 | 2.24% | yes |
| 2 | 250 | 120 | 38 | 110 | 250 | 0.00 | 15.3 | 137 | 28 | 6.63% | 46 | 2.33% | yes |
| 2 | 300 | 142 | 43 | 130 | 350 | 0.00 | 23.8 | 152 | 44 | 7.48% | 46 | 2.63% | yes |
| 2 | 350 | 167 | 24 | 220 | 450 | 0.00 | 27.0 | 172 | 46 | 8.94% | 46 | 3.29% | no |
| 4 | 300 | 144 | 16 | 44 | 64 | 0.00 | 21.0 | 166 | 42 | 7.48% | 46 | 2.84% | yes |
| 4 | 500 | 241 | 11 | 36 | 200 | 0.00 | 17.9 | 109 | 26 | 15.17% | 85 | 5.27% | yes |
| 4 | 700 | 340 | 12 | 22 | 39 | 0.00 | 25.6 | 158 | 35 | 21.06% | 86 | 7.38% | yes |
| 4 | 900 | 433 | 15 | 35 | 77 | 0.00 | 33.6 | 232 | 42 | 29.56% | 86 | 9.59% | yes |
| 4 | 1100 | 420 | 470 | 1500 | 2200 | 0.00 | 43.3 | 384 | 105 | 28.58% | 121 | 8.63% | no |
| 4 | 1300 | 409 | 780 | 3200 | 4700 | 0.00 | 41.9 | 378 | 151 | 24.25% | 126 | 8.90% | no |
| 8 | 800 | 383 | 26 | 95 | 250 | 0.00 | 46.2 | 444 | 103 | 21.26% | 164 | 6.67% | yes |
| 8 | 1000 | 468 | 48 | 250 | 610 | 0.00 | 56.0 | 505 | 132 | 28.24% | 166 | 9.45% | no |
| 8 | 1200 | 521 | 20 | 830 | 1500 | 0.00 | 58.4 | 529 | 122 | 48.85% | 184 | 9.78% | no |
| 12 | 1200 | 455 | 300 | 1600 | 2400 | 0.00 | 64.1 | 578 | 135 | 52.81% | 224 | 12.25% | no |
| 16 | 1600 | 526 | 800 | 2200 | 3300 | 0.16 | 53.9 | 552 | 160 | 41.65% | 245 | 10.11% | no |

## Result

| N | best level at p95<=200 ms, 0% fail | rps | rps / worker | what happens past it |
|---|---|---|---|---|
| 1 | 140 users | 66 | 66 | 180 users: 80 rps, p95 530 ms (knee) |
| 2 | 300 users | 142 | 71 | 350 users: 167 rps, p95 220 ms |
| 4 | 900 users | 433 | 108 | 1100 users: throughput flat (420), p95 1.5 s, then 3.2 s |
| 8 | 800 users | 383 (1000 users: 468 rps, p95 250 ms) | 48-58 | 1200 users: 521 rps max, p95 830 ms |
| 12 | none tested clean (1200 users already p95 1.6 s) | 455 | - | worse than N=8 |
| 16 | none (1600 users) | 526, 0.16% fail | - | no gain, failures start |

Best: N=4 at ~430 rps (p95 35 ms), the same as N=8 within the SLO. Absolute max throughput ~520 rps (N=8, p95 830 ms). N>8 gives nothing.

## Bottleneck at the top

Machine-wide CPU contention, led by gateway CPU. At N=8 the gateway uses ~5 cores, Locust ~1.2-1.3, Postgres ~0.3-0.5 of a core (docker stats), Redis ~0.1; whole machine only 56-64%, but the 20 logical CPUs are hyperthreads and Docker/WSL plus Locust share them, so extra uvicorn workers (N=12, 16) just contend. Postgres and Redis are not saturated (PG connections 166-245 of 400). The generator is not the limit before N=4/900 users (<=0.4 core); at 1100+ users on N=4 it uses 1-1.5 cores while the gateway is at ~3.8 cores, so the gateway is the limit there.

## Profile at N=1 (cProfile of the single worker at ~120 users, no code changes)

A single worker tops out near 80 rps while using only ~85% of a core and the event loop idle ~30% of the time: it is latency-chained, not purely CPU-bound. Every action does serial round trips on one loop: Redis GET session, Postgres audit INSERT + commit (runner), a second commit, Redis SET session, Redis GET customer ref, Redis XADD event, then SQLAlchemy session close/rollback.

1. `gateway/app/routes/actions/details.py:28-34` (`_score`, used by `branch_lookup` at line 54): builds `difflib.SequenceMatcher` for every query-word x branch-word pair, ~125k `find_longest_match` calls in the run, tens of ms of pure CPU per call, blocking the event loop for everyone.
2. `gateway/app/routes/actions/_runner.py:77-101` (`finish`) and `:171-182`: two DB commits per action (handler commit at 173, audit commit at 82) plus Redis GET/SET/GET/XADD, all awaited serially; `db.close` returning the connection (rollback round trip) was ~9 s cumulative in the profile.
3. Windows proactor sockets: `WSASend` 3.4 s of 62 s (~5%) and `events.py:33-36` `publish` (`_clean` regex redaction + json) per request. `builtins.compile` showed up but is import-time only.

## Findings

- `gateway/app/jobs.py:5` shortcut (no cross-worker lock): with N=8 workers all running the jobs loop at startup, workers wedged on `collection_cases` UPDATE locks (one connection "idle in transaction" for 6+ min) and blocked a reseed. Needs a pg advisory lock or one jobs worker before running more than ~4 workers. Run with `JOBS_INTERVAL_S=0` for measurements.
- py-spy could not be downloaded (network timeout), so cProfile via a scratch launcher (not committed) was used; ranking is approximate.
