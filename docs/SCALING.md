# Scaling to 100,000 requests per second

This is the target architecture for running LoanLoop at 100,000 gateway requests per second. It is sized from measurements of the current gateway. [What exists today](#what-exists-today) lists which parts are in the code and which are still to be built.

## Contents

- [The target](#the-target)
- [Measured starting point](#measured-starting-point)
- [Architecture](#architecture)
- [Sizing](#sizing)
- [The request path](#the-request-path)
- [Data layer](#data-layer)
- [Voice layer](#voice-layer)
- [Surviving failures](#surviving-failures)
- [Behaviour under overload](#behaviour-under-overload)
- [Security at scale](#security-at-scale)
- [What exists today](#what-exists-today)
- [How to prove it](#how-to-prove-it)

## The target

| Goal | Value |
|---|---|
| Gateway throughput | 100,000 requests per second, sustained |
| Gateway latency | p95 under 50 ms per action |
| Zone failure | Full throughput with one of three zones lost |
| Audit | No action answered before its audit record is stored in at least two zones |
| Security | Tiers, masking, limits and read-back unchanged |

A call produces a request only every few seconds, so this is a very large number of calls. In the load test, 1,000 concurrent calls made about 86 requests per second. At that pace, 100,000 requests per second is about **1.16 million concurrent calls**. The pace comes from simulated callers, so measure real calls before relying on the call count.

## Measured starting point

| Measurement | Result |
|---|---|
| One gateway, 4 workers, 900 simulated callers | 433 requests per second, p50 15 ms, p95 35 ms, p99 77 ms, 0 errors |
| Gateway CPU at that load | About 2.3 cores |
| Next step up, 1,100 callers | No more throughput, and p95 rises to 1.5 s. The gateway is the limit; Postgres and Redis are not full. |

Everything ran on one laptop, including the load generator, Postgres and Redis. The full sweep from 1 to 16 workers is in [tools/out/scale/SWEEP.md](../tools/out/scale/SWEEP.md). It was measured before the per-call lock was added to the action runner, so repeat it before buying capacity.

**Why this can grow sideways:** the gateway keeps no call state in its own memory. Sessions, limits and locks live in Redis and bank data lives in Postgres, so any worker can serve any request. So far only one replica has been run. Running several also needs the background-jobs lock listed under [What exists today](#what-exists-today).

## Architecture

```mermaid
flowchart TB
  CALL["Callers<br/>phone (SIP) and browser (WebRTC)"] --> EDGE["Media edge"]
  STAFF["Staff and customer apps"] --> WAF["CDN and web firewall"]

  subgraph REGION["Primary region, spread over three zones"]
    EDGE --> VOICE["Voice workers<br/>scale on active calls"]
    VOICE --> LB["Internal load balancer"]
    WAF --> LB
    LB --> GW["Gateway: 495 replicas<br/>165 per zone, 4 workers each"]

    GW --> REDIS[("Redis Cluster<br/>12 primaries, 12 replicas<br/>sessions, limits, locks")]
    GW --> PGB["PgBouncer"]
    PGB --> PG[("Postgres<br/>16 shards by customer<br/>standby and read replicas")]
    GW --> LOG[["Event log (Kafka)<br/>3 copies of every record"]]

    LOG --> AUD["Audit writers"]
    LOG --> SMS["SMS and push senders"]
    LOG --> LIVE["Live dashboard feed"]
    AUD --> ARCH[("Audit store<br/>partitioned by day")]
  end

  VOICE <--> AI["AI routing layer<br/>quotas, retries, circuit breakers"]
  AI <--> SPEECH["Gnani speech<br/>Prisma and Timbre"]
  AI <--> LLM["Sarvam LLM"]
```

## Sizing

| Component | Size | How it was worked out |
|---|---|---|
| Gateway replicas | 495, on 3 zones | 100,000 / 433 = 231 replicas at the very edge of the measured rate. With 495, normal load is 202 requests per second each (47% of measured). |
| Gateway after losing a zone | 330 | 303 requests per second each (70% of measured). In the sweep, p95 was 22 ms at 340. |
| Gateway workers and CPU | 1,980 workers, 1,980 vCPU | 4 workers and 4 vCPU per replica. The measured load used about 2.3 cores. |
| Database connections | Up to 29,700 from the gateway | 1,980 workers x 15 pooled connections. PgBouncer reduces these to a few hundred per shard. |
| Postgres shards | 16 | About 6,250 requests per second each |
| Redis primaries | 12 | About 6 operations per request gives 600,000 per second, or 50,000 per primary |
| Audit records | 100,000 per second | One per action. At 300 bytes each, about 30 MB per second, or 2.6 TB per day at constant peak. |
| Live calls | 1.16 million | 86 requests per second for every 1,000 calls |
| Voice workers | 3,492, on 3 zones | 500 calls per worker with one zone lost, and 333 normally. Today's limit is 50. |

The first three rows are based on a measurement. The Postgres, Redis, record-size and voice-worker figures are planning assumptions that each need their own load test. The gateway count assumes throughput grows in line with replicas, which holds only if the shared data layer keeps up.

## The request path

The slow work moves off the request. A caller waits only for the session, the bank data and one durable write to the event log.

```mermaid
sequenceDiagram
  autonumber
  participant V as Voice worker
  participant G as Gateway replica
  participant R as Redis Cluster
  participant P as Postgres shard
  participant K as Event log
  participant W as Background consumers

  V->>G: POST /actions/emi_info
  G->>G: Check secret, scrub, validate
  G->>R: Lock call, load session
  R-->>G: Session and tier
  G->>P: Run the action
  P-->>G: Bank data
  G->>K: Append audit record
  K-->>G: Stored on a majority of copies
  G->>R: Save session, release lock
  G-->>V: Masked sentence to speak
  K->>W: Audit rows, SMS, live events
```

For actions that change bank data, the audit record is written to an outbox table in the same Postgres transaction and forwarded to the event log. A change can then never exist without its audit record, even if the replica dies between the two steps.

## Data layer

**Postgres**

- **Sharded by customer.** An action touches one customer, so it stays on one shard. Branches and FAQs are small and are copied to every shard.
- **Lookup by mobile.** Verification starts from a mobile number, so a small directory maps a keyed hash of the number to its shard. It is cached in Redis.
- **Reads and writes are split.** Balance and EMI lookups can use a replica. Payments, approvals and anything the caller has just changed use the primary.
- **Work that crosses customers** is kept off the shards. Staff panels, the collections queue and reports read from a separate store fed by the event log. Approval and call IDs carry their shard number, so those lookups go straight to the right place.
- **PgBouncer** runs in transaction mode in front of every shard. The gateway's driver, asyncpg, uses prepared statements, so PgBouncer must be set up to support them or the driver's statement cache turned off.
- **Standbys are synchronous.** Each primary confirms a commit only once a standby in another zone has it.

**Redis Cluster**

- Session and lock keys are renamed to share a hash tag, so everything about one call sits on one node.
- Guess limits are global, so changing gateway replica never gives an attacker extra guesses.
- Redis copies data to its replicas asynchronously, so a failover can lose the last writes. For that reason, used read-backs and failed-verification counts are recorded in Postgres, and Redis only caches them.
- If Redis is unavailable, the gateway refuses verification rather than skipping the limit.

**Event log and audit**

- Records are partitioned by call, which keeps each call's history in order.
- Writers insert in batches, so 100,000 records per second become a few hundred inserts.
- Audit storage is partitioned by day. Recent data stays in the database and older data moves to object storage. Retention is set to at least six months.

## Voice layer

Voice workers hold the audio stream and run the conversation.

- **Call state moves to Redis**, so another worker can pick up a call after a failure.
- **Workers scale on active calls**, not CPU, because most of a call is spent waiting on speech and the LLM.
- **The AI routing layer** owns provider quotas, retries with jitter and circuit breakers. If the LLM is unavailable, FAQ answers still work and other calls go to a person.

Provider capacity is the first thing to settle. 1.16 million live calls need speech and LLM capacity agreed in advance with Gnani and Sarvam, and probably several pools or providers. The gateway is the easier half of this design.

## Surviving failures

```mermaid
flowchart LR
  subgraph P["Primary region: Mumbai"]
    A["Zone A<br/>165 gateways"]
    B["Zone B<br/>165 gateways"]
    C["Zone C<br/>165 gateways"]
    D[("Postgres primaries<br/>Redis, event log")]
    A --- D
    B --- D
    C --- D
  end
  subgraph S["Standby region: Hyderabad"]
    E["Gateways at low scale,<br/>raised on failover"]
    F[("Postgres and<br/>event log replicas")]
    E --- F
  end
  D -->|"asynchronous replication"| F
```

| Failure | What happens |
|---|---|
| A gateway replica dies | The load balancer drops it and the voice worker retries. Each change carries an idempotency key, so a retry cannot apply it twice. |
| A zone is lost | The other two carry the full load at 70% of the measured rate, while autoscaling adds replicas. |
| A Postgres primary fails | Its synchronous standby is promoted, with no committed change lost. Only one shard in 16 pauses. |
| A Redis primary fails | Its replica takes over. Sessions on that node are ended, because their last writes may be missing, and those callers verify again. |
| The region is lost | Hyderabad is promoted. Live calls drop, and the last few seconds of changes and audit records can be lost, so payments from that window are reconciled. Both regions are in India, so data stays in the country. |

## Behaviour under overload

Load is shed in a fixed order, and a security check is never one of the things dropped:

1. Delay statements and other non-urgent SMS.
2. Slow the live dashboard feed.
3. Pause outbound collection calls.
4. Send new inbound calls to a queue or a person.

Calls already in progress keep priority throughout.

## Security at scale

The rules in the [security model](../README.md#security-model) do not change. Scale adds these requirements:

- Mutual TLS between services, in addition to the shared secret
- Encryption keys in a managed key service, with rotation
- A separate database role for audit writers that can insert but not update or delete
- The same secret-scrubbing step on every replica, before anything is written to the event log

## What exists today

| Part | Status |
|---|---|
| Gateway that keeps no call state in memory | In the code |
| Sessions, limits and per-call lock in Redis | In the code |
| Separate Redis connections for live event streams | In the code |
| Audit record for every action | In the code, written to Postgres during the request |
| Docker images for the gateway and voice service | In the code |
| One runner for background jobs across workers, configurable database pool | Written on a local branch, not merged |
| Several replicas behind a load balancer | To build |
| Redis Cluster support, and read-back and guess counts in Postgres | To build |
| PgBouncer, shards, standbys and the staff read store | To build |
| Event log, outbox and background consumers | To build |
| Idempotency keys on changes | To build |
| Voice call state in Redis | To build. Calls live in memory today, with a limit of 50 per process. |
| AI routing layer | To build. Basic provider fallback exists. |
| Telephone lines and media edge | To build. Calls use the browser today. |

## How to prove it

Each stage has to hold p95 under 50 ms with no errors before the next one starts.

| Stage | Load | What it proves |
|---|---|---|
| 1 | 433 requests per second | One gateway replica (done, on a laptop) |
| 2 | 2,000 | Replicas behind a load balancer, with the load generator on separate machines |
| 3 | 10,000 | PgBouncer, Redis Cluster and the event log |
| 4 | 30,000 | Sharding, and the loss of one zone |
| 5 | 100,000 | The full design, held for an hour |

The existing [Locust load test](../tools/loadtest/README.md) covers stage 1 and can run distributed for the later ones.
