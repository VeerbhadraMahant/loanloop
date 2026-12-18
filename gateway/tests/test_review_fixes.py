"""Failing-first tests for the review fixes (group A, gateway). Frozen once the fixes start."""
import asyncio
import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.clock import today_ist
from app.db.models import ServiceRequest
from app.db.session import SessionLocal
from app.jobs import compute_dues
from app.speak import rupees
from tests.conftest import call

OUT = 201  # Vikram Sawant: outbound demo persona (customer, loan and case id)
INBOUND_CASE_CUSTOMER = OUT
STAFF_PW = os.environ["DEMO_STAFF_PASSWORD"]
BEARER_D = {"Authorization": "Bearer test-dash"}
GATEWAY_DIR = Path(__file__).resolve().parent.parent


async def staff_headers(client, who):
    r = await client.post("/auth/staff/login", json={"email": f"{who}@loanloop.demo", "password": STAFF_PW})
    assert r.status_code == 200, r.text
    return {"X-LL-Staff-Session": r.json()["session_id"]}


# ---- 1. inbound tier-1 callers must not reach PTP / RTP (dues are tier 2) ----
async def test_inbound_tier1_record_ptp_is_refused_without_dues(client, fresh, mk_session):
    await mk_session(OUT, tier=1)
    async with SessionLocal() as db:
        d = await compute_dues(db, OUT, today_ist())
    when = (today_ist() + timedelta(days=3)).isoformat()
    r = await call(client, "record_ptp", amount=1000, promised_date=when)
    assert not r["ok"] and r["error_code"] == "TIER_TOO_LOW" and r["next"] == "need_tier_2"
    assert rupees(d["amount"] + d["charges"]) not in r["speak"] and rupees(d["amount"]) not in r["speak"]


async def test_inbound_tier1_record_rtp_is_refused(client, fresh, mk_session):
    await mk_session(OUT, tier=1)
    r = await call(client, "record_rtp", reason_code="other")
    assert not r["ok"] and r["error_code"] == "TIER_TOO_LOW" and r["next"] == "need_tier_2"


async def test_outbound_tier1_bound_to_case_can_still_record_rtp(client, fresh, mk_session):
    await mk_session(OUT, tier=1, direction="outbound", case_id=OUT)
    r = await call(client, "record_rtp", reason_code="other")
    assert r["ok"] and r["data"]["reason_code"] == "other"


# ---- 2. POST /dashboard/jobs/run is admin-only ----
async def test_jobs_run_rejects_dashboard_bearer(client):
    assert (await client.post("/dashboard/jobs/run", headers=BEARER_D)).status_code in (401, 403)


async def test_jobs_run_rejects_bank_manager(client):
    h = await staff_headers(client, "manager")
    assert (await client.post("/dashboard/jobs/run", headers=h)).status_code == 403


async def test_jobs_run_allows_admin(client):
    h = await staff_headers(client, "admin")
    assert (await client.post("/dashboard/jobs/run", headers=h)).status_code == 200


async def test_dashboard_reads_still_accept_bearer(client):
    assert (await client.get("/dashboard/collections", headers=BEARER_D)).status_code == 200


# ---- 3. log redaction reaches child loggers (CLAUDE.md 6.8) ----
def test_child_logger_output_is_redacted_in_a_fresh_process():
    code = ("from app.logging import install; install(); import logging; "
            "logging.getLogger('actions').warning('caller 9000014417 failed')")
    p = subprocess.run([sys.executable, "-c", code], cwd=GATEWAY_DIR, capture_output=True, text=True, timeout=60)
    assert "failed" in p.stderr
    assert "9000014417" not in p.stderr


def test_redact_masks_spaced_mobile():
    from app.logging import redact
    out = redact("call me on 98765 43210 please")
    assert "98765 43210" not in out and "9876543210" not in out and "please" in out


# ---- 4. SSE has its own small redis pool ----
def test_sse_stream_uses_its_own_small_pool():
    # Required interface: app.events.stream_redis, a redis.asyncio.Redis with its own connection pool (max_connections <= 50)
    from app import events, sessions
    sse = events.stream_redis
    assert sse.connection_pool is not sessions.redis.connection_pool
    assert sse.connection_pool.max_connections <= 50


# ---- 5. a read-back confirmation is consumed once, even under concurrency (CLAUDE.md 6.7) ----
async def test_concurrent_emi_date_change_creates_one_request(client, make_session, priya):
    await make_session(tier=2)
    await call(client, "confirm_readback", field="new_day", value="12")

    async def count():
        async with SessionLocal() as db:
            return await db.scalar(select(func.count()).select_from(ServiceRequest).where(
                ServiceRequest.type == "emi_date_change", ServiceRequest.customer_id == priya.id))

    before = await count()
    rs = await asyncio.gather(*[client.post("/actions/emi_date_change", json={"call_id": "call1", "language": "en", "new_day": 12},
                                            headers={"X-Gateway-Secret": "test-secret"}) for _ in range(4)])
    assert [r.status_code for r in rs] == [200] * 4
    assert sum(r.json()["ok"] for r in rs) == 1
    assert await count() - before == 1
