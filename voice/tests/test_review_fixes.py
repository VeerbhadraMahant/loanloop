"""Review fixes (group B): chunked upload cap and per-owner live-call cap."""
from voice.tests.test_auth import CUST_A, CUST_B, env, start  # noqa: F401 (env is a fixture)

NO_DEFAULT_AUTH = True  # same opt-out as test_auth: identities come from explicit headers


def test_chunked_upload_over_cap_is_413_and_reading_stops_early(env):
    import asyncio

    from voice.app import MAX_UPLOAD

    c, _ = env
    pulled, sent = [], []

    async def receive():  # a chunked body: no Content-Length, 64 chunks of MAX_UPLOAD/8
        i = len(pulled)
        pulled.append(i)
        return {"type": "http.request", "body": b"x" * (MAX_UPLOAD // 8), "more_body": i < 63}

    async def send(msg):
        sent.append(msg)

    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "scheme": "http",
             "path": "/calls", "raw_path": b"/calls", "query_string": b"tts=false", "root_path": "", "server": ("t", 80),
             "client": ("t", 1), "state": {}, "app": c.app,
             "headers": [(b"authorization", b"Bearer dev-dashboard-token-change-me"), (b"content-type", b"application/json"),
                         (b"transfer-encoding", b"chunked"), (b"host", b"127.0.0.1:8100")]}
    asyncio.run(c.app(scope, receive, send))
    assert next(m["status"] for m in sent if m["type"] == "http.response.start") == 413
    assert len(pulled) < 64  # stop reading once the cap is passed instead of buffering the whole body


def test_fourth_live_call_is_429_other_identity_unaffected_and_ending_frees_a_slot(env):
    c, _ = env
    ids = [start(c, CUST_A).json()["call_id"] for _ in range(3)]
    assert start(c, CUST_A).status_code == 429
    assert start(c, CUST_B).status_code == 200  # another identity has its own allowance
    c.app.state.calls[ids[0]]["ended"] = True
    assert start(c, CUST_A).status_code == 200
