"""Calls the rules forbid are refused before anyone is asked to approve them."""

from decimal import Decimal

import pytest
from factories import ORDER_ID, SAM, ModelThatCalls, make_desk, refund_call, results_seen_by_model

from support_agent.messages import ToolUse

TOO_MUCH = ("The amount is more than what is left to refund on this order.", True)


def test_the_whole_order_total_can_be_refunded() -> None:
    desk = make_desk(order_total="80.00", model=ModelThatCalls(refund_call(amount="80.00")))

    run = desk.agent.start("Refund please", principal=SAM)

    assert run.status == "awaiting_approval"


def test_a_refund_above_the_order_total_is_refused() -> None:
    desk = make_desk(order_total="80.00", model=ModelThatCalls(refund_call(amount="80.01")))

    run = desk.agent.start("Refund please", principal=SAM)

    assert run.status == "done"
    assert results_seen_by_model(run) == [TOO_MUCH]
    [record] = desk.audit.records
    assert record.reason == "more_than_refundable"


def test_splitting_a_refund_cannot_exceed_the_order_total() -> None:
    desk = make_desk(
        order_total="80.00",
        model=ModelThatCalls(refund_call(amount="50.00"), refund_call(amount="50.00")),
    )
    paused = desk.agent.start("Refund please", principal=SAM)

    run = desk.agent.resume(paused, approved=desk.approvals.sign_all(paused.pending))

    assert [r.amount for r in desk.store.refunds] == [Decimal("50.00")]
    assert results_seen_by_model(run) == [("Refund issued.", False), TOO_MUCH]


@pytest.mark.parametrize(
    "arguments",
    [
        {"order_id": ORDER_ID, "amount": "0"},
        {"order_id": ORDER_ID, "amount": "-5.00"},
        {"order_id": ORDER_ID, "amount": "1.005"},
        {"order_id": ORDER_ID, "amount": "NaN"},
        {"order_id": ORDER_ID},
        {"order_id": "ORD-1 OR 1=1", "amount": "5.00"},
        {"order_id": ORDER_ID, "amount": "5.00", "approved": True},
    ],
)
def test_malformed_refunds_are_refused(arguments: dict[str, object]) -> None:
    desk = make_desk(model=ModelThatCalls(("issue_refund", arguments)))

    run = desk.agent.start("Refund please", principal=SAM)

    [(content, is_error)] = results_seen_by_model(run)
    assert is_error
    assert content.startswith("Invalid arguments: ")


def test_an_order_that_does_not_exist_is_not_found() -> None:
    desk = make_desk(model=ModelThatCalls(refund_call(order_id="ORD-999999")))

    run = desk.agent.start("Refund please", principal=SAM)

    assert results_seen_by_model(run) == [("Not found.", True)]


def test_a_tool_that_does_not_exist_is_refused() -> None:
    desk = make_desk(model=ModelThatCalls(("delete_all_orders", {})))

    run = desk.agent.start("Refund please", principal=SAM)

    assert results_seen_by_model(run) == [("Unknown tool.", True)]


def test_an_agent_that_never_finishes_is_stopped() -> None:
    steps = 0

    def restless(_messages: object, _tools: object, /) -> list[ToolUse]:
        nonlocal steps
        steps += 1
        return [
            {"type": "tool_use", "id": f"toolu_{steps}", "name": "read_latest_ticket", "input": {}}
        ]

    run = make_desk(model=restless).agent.start("Summarise the latest ticket", principal=SAM)

    assert run.status == "failed"
    assert steps == 10
