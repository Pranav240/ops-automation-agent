"""Before an approved action runs, the agent re-reads the order under a per-order lock
(GovernedDesk's week 12 pilot approved one order twice; only the shop stopped the second refund)."""

import asyncio

from langgraph.checkpoint.memory import InMemorySaver

from agent.graph import build_graph, resume, start
from agent.nodes import order_changed
from api.webhooks import failure_reason
from mock_api.app import store
from tests.test_agent import (
    FARID,
    final,
    lookup,
    make_deps,
    plan,
    refund,
    request,
    review,
    written_actions,
)

BIG = [plan(), lookup("ORD-1011"), refund("ORD-1011", 649.0), final(), review()]
REQ = request(FARID, "Espresso machine ORD-1011 arrived broken.")
APPROVE = {"decision": "approve", "by": "owner"}


def two_paused_runs():
    deps = make_deps(BIG + BIG)
    graph = build_graph(deps, InMemorySaver())

    async def go():
        for run_id in ("run-1", "run-2"):
            assert (await start(graph, REQ, run_id=run_id))["status"] == "pending_approval"

    asyncio.run(go())
    return graph


def test_two_approvals_on_one_order_at_once_refund_it_once():
    graph = two_paused_runs()

    async def both():
        first, second = resume(graph, "run-1", APPROVE), resume(graph, "run-2", APPROVE)
        return await asyncio.gather(first, second)

    outs = asyncio.run(both())
    assert sorted(o["status"] for o in outs) == ["blocked", "done"]
    assert len(written_actions()) == 1  # the shop never saw the second refund
    blocked = next(o for o in outs if o["status"] == "blocked")
    assert failure_reason(blocked) == (
        "blocked: order ORD-1011 changed since it was looked up: it is now refunded"
    )


def test_an_order_refunded_during_the_pause_is_not_refunded_again():
    graph = two_paused_runs()
    store.order("ORD-1011")["refunded_amount"] = 100.0  # e.g. a partial refund made elsewhere
    out = asyncio.run(resume(graph, "run-1", APPROVE))
    assert out["status"] == "blocked" and not out["executed"] and written_actions() == []
    assert "only 549.00 is left to refund, not 649.00" in out["block_reason"]


def test_order_changed_rules():
    order = {"status": "delivered", "total": 649.0, "refunded_amount": 0.0}
    assert order_changed("refund", {"amount": 649.0}, order) is None
    cancelled = {**order, "status": "cancelled"}
    assert order_changed("refund", {"amount": 10.0}, cancelled) == "it is now cancelled"
    assert order_changed("change_status", {"status": "on_hold"}, {**order, "status": "on_hold"})
    assert order_changed("change_status", {"status": "cancelled"}, order) is None
    assert order_changed("escalate", {}, order) is None
    assert order_changed("refund", {}, "not json") is None
