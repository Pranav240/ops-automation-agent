"""Per-order locks for approved actions: re-read the order and act while holding one.

GovernedDesk's week 12 pilot approved one order twice; only the shop's own check stopped the
second refund. Week 13 added an in-process lock, which holds only inside one process: a second
Ops API instance or a separate worker would not see it. PostgresOrderLocks takes an advisory lock
in the shared database instead, which every process sees. Transaction level (not session level),
so it also works through a transaction-mode pooler such as Neon's.
"""

import asyncio
from contextlib import asynccontextmanager

import psycopg

KEY_SQL = "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))"


class LocalOrderLocks:
    """One asyncio lock per order, inside this process only (tests, local runs)."""

    def __init__(self):
        self.locks: dict[str, asyncio.Lock] = {}

    @asynccontextmanager
    async def hold(self, order_id: str):
        async with self.locks.setdefault(order_id, asyncio.Lock()):
            yield


class PostgresOrderLocks:
    """An advisory lock in Postgres per order, shared by every process using the database. The lock
    is released when the transaction ends, also if the process dies."""

    def __init__(self, conninfo: str):
        self.conninfo = conninfo

    @asynccontextmanager
    async def hold(self, order_id: str):
        async with await psycopg.AsyncConnection.connect(self.conninfo) as conn:
            async with conn.transaction():
                await conn.execute(KEY_SQL, [f"ops-order:{order_id}"])
                yield
