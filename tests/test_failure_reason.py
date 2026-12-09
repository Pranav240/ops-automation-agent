"""Why a finished run did not act, shown to GovernedDesk (its week 12 pilot showed nothing)."""

from datetime import UTC, datetime

from api.app import view
from api.webhooks import failure_reason

REFUSED = {
    "status": "failed",
    "action": "refund",
    "executed": False,
    "args": {"order_id": "ORD-1048", "amount": 699.0},
    "reply": "r",
    "api_result": {"status": 409, "body": {"detail": "order is refunded"}},
}


def run(status, result, error=None):
    return {
        "run_id": "r1",
        "request_id": "q1",
        "tenant_id": "brightcart",
        "status": status,
        "result": result,
        "error": error,
        "created_at": datetime.now(UTC),
        "updated_at": None,
    }


def test_the_shop_refusing_an_action_is_explained():
    assert failure_reason(REFUSED) == "the shop refused the refund (HTTP 409: order is refunded)"
    assert (
        view(run("failed", REFUSED))["error"]
        == "the shop refused the refund (HTTP 409: order is refunded)"
    )


def test_blocked_and_plain_text_bodies_are_explained():
    assert failure_reason({"status": "blocked"}).startswith("blocked:")
    plain = {**REFUSED, "api_result": {"status": 503, "body": "upstream down"}}
    assert failure_reason(plain) == "the shop refused the refund (HTTP 503: upstream down)"


def test_successful_runs_and_crashes_keep_their_own_error():
    done = {
        **REFUSED,
        "status": "done",
        "executed": True,
        "api_result": {"status": 200, "body": {}},
    }
    assert failure_reason(done) is None and view(run("committed", done))["error"] is None
    assert view(run("failed", None, error="FakeProvider: boom"))["error"] == "FakeProvider: boom"
