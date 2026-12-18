"""Deploy and script config rules (pure file/unit tests, no database)."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
RENDER_URL = "postgresql+asyncpg://u:p@dpg-abc.singapore-postgres.render.com/db"


@pytest.fixture(scope="session", autouse=True)
def _db():  # overrides conftest's DB-seeding fixture: these tests need no database
    yield


@pytest.fixture(autouse=True)
def _redis_clean():  # overrides conftest's Redis flush
    yield


def _voice_env() -> dict:
    import yaml

    doc = yaml.safe_load((ROOT / "render.yaml").read_text(encoding="utf-8"))
    voice = next(s for s in doc["services"] if s["name"] == "loanloop-voice")
    return {e["key"]: str(e.get("value", "")) for e in voice["envVars"]}


def test_render_voice_does_not_enable_dev_lab():
    env = _voice_env()
    assert env.get("VOICE_DEV", "0").lower() in ("0", "false")


def test_render_voice_has_no_public_dev_opt_in():
    assert _voice_env().get("VOICE_DEV_PUBLIC", "0") != "1"


def test_compose_publishes_postgres_and_redis_on_loopback_only():
    import yaml

    doc = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    for name in ("postgres", "redis"):
        ports = doc["services"][name]["ports"]
        assert ports, name
        for p in ports:
            assert str(p).startswith("127.0.0.1:"), f"{name} publishes {p} on all interfaces"


def _start_ps1() -> str:
    return (ROOT / "start.ps1").read_text(encoding="utf-8")


def test_start_script_does_not_require_ollama():
    text = _start_ps1().lower()
    assert "ollama" not in text
    assert "qwen3" not in text


def test_start_script_does_not_set_ollama_fallback():
    assert not re.search(r"LLM_FALLBACK\s*=\s*'?ollama", _start_ps1(), re.I)


def test_start_script_still_sets_sarvam_provider():  # guard: passes now, must keep passing
    assert "LLM_PROVIDER='sarvam'" in _start_ps1()


@pytest.mark.parametrize("url", [
    "postgresql+asyncpg://u:p@localhost:55432/db",
    "postgresql+asyncpg://u:p@127.0.0.1/db",
    "postgresql+asyncpg://u:p@[::1]:5432/db",
    "postgresql+asyncpg://u:p@postgres:5432/db",
])
def test_assert_local_db_accepts_local_hosts(url):
    from app.db.seed import assert_local_db

    assert assert_local_db(url) is None


@pytest.mark.parametrize("url", [RENDER_URL, "postgresql+asyncpg://u:p@db.example.com/db", "postgresql+asyncpg://u:p@10.0.0.5/db"])
def test_assert_local_db_refuses_remote_hosts(url):
    from app.db.seed import assert_local_db

    with pytest.raises(RuntimeError):
        assert_local_db(url)


async def test_seed_refuses_remote_database_before_connecting():
    import asyncio

    from sqlalchemy.ext.asyncio import create_async_engine

    from app.db.seed import seed

    eng = create_async_engine(RENDER_URL)
    try:
        with pytest.raises(RuntimeError):
            await asyncio.wait_for(seed(eng), timeout=15)
    finally:
        await eng.dispose()
