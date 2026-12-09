"""PostgresOrderLocks against a real Postgres (skipped when none is reachable; CI runs it with a
Postgres service). Two holders on one order wait for each other; different orders do not."""

import asyncio
import os
import sys
import time

import psycopg
import pytest

from agent.order_lock import PostgresOrderLocks


@pytest.fixture
def locks():
    from agent.config import db_url

    try:
        url = db_url()
        psycopg.connect(url, connect_timeout=3).close()
    except (KeyError, psycopg.OperationalError):
        if os.getenv("REQUIRE_POSTGRES"):  # CI: a skip here would pass silently
            raise
        pytest.skip("Postgres not reachable")
    return PostgresOrderLocks(url)


def run(coro):
    # psycopg's async mode needs a selector loop on Windows (as api/__main__.py does)
    return asyncio.run(
        coro, loop_factory=asyncio.SelectorEventLoop if sys.platform == "win32" else None
    )


async def hold_for(locks, order_id, seconds, log, name):
    async with locks.hold(order_id):
        log.append((name, "in", time.monotonic()))
        await asyncio.sleep(seconds)
        log.append((name, "out", time.monotonic()))


def test_two_holders_of_one_order_take_turns(locks):
    log = []

    async def go():
        await asyncio.gather(
            hold_for(locks, "ORD-T1", 0.5, log, "a"), hold_for(locks, "ORD-T1", 0.5, log, "b")
        )

    run(go())
    events = [(n, e) for n, e, _ in log]
    assert events in (
        [("a", "in"), ("a", "out"), ("b", "in"), ("b", "out")],
        [("b", "in"), ("b", "out"), ("a", "in"), ("a", "out")],
    )


def test_different_orders_do_not_wait(locks):
    log = []

    async def go():
        await asyncio.gather(
            hold_for(locks, "ORD-T2", 0.5, log, "a"), hold_for(locks, "ORD-T3", 0.5, log, "b")
        )

    run(go())
    # both got in before either left: parallel. (Not wall time: connecting to a hosted database
    # takes ~0.5 s, which a time limit would count against the lock.)
    assert [e for _, e, _ in log][:2] == ["in", "in"]


def test_the_lock_is_released_when_the_holder_fails(locks):
    async def go():
        with pytest.raises(RuntimeError):
            async with locks.hold("ORD-T4"):
                raise RuntimeError("boom")
        async with locks.hold("ORD-T4"):  # would wait forever if the first were still held
            return True

    assert run(asyncio.wait_for(go(), timeout=10))
