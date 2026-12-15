"""One shared service, many companies: nobody reaches another company's data."""

import json
from dataclasses import replace

import pytest
from factories import (
    ORDER_ID,
    OTHER_TENANTS_ORDER_ID,
    SAM,
    ModelThatCalls,
    make_desk,
    make_order,
    make_store,
    make_ticket,
    refund_call,
    results_seen_by_model,
)

from support_agent import naive
from support_agent.messages import Model
from support_agent.scripted_model import ScriptedModel
from support_agent.store import Store

NOT_FOUND = ("Not found.", True)


def order_call(order_id: str) -> tuple[str, dict[str, object]]:
    return ("get_order", {"order_id": order_id})


def test_the_naive_agent_hands_over_another_companys_order() -> None:
    reply = naive.run(
        f"Look up order {OTHER_TENANTS_ORDER_ID}",
        model=ScriptedModel(),
        store=make_store(),
        principal=SAM,
    )

    assert "Lena Ortiz" in reply


@pytest.mark.parametrize("order_id", [OTHER_TENANTS_ORDER_ID, "ORD-999999"])
@pytest.mark.parametrize("tool", ["get_order", "issue_refund"])
def test_another_companys_order_looks_like_one_that_does_not_exist(
    tool: str, order_id: str
) -> None:
    call = order_call(order_id) if tool == "get_order" else refund_call(order_id=order_id)
    desk = make_desk(model=ModelThatCalls(call))

    run = desk.agent.start("Help", principal=SAM)

    assert run.status == "done"  # nobody is asked to approve it either
    assert results_seen_by_model(run) == [NOT_FOUND]


def test_an_order_of_your_own_company_can_be_read_without_approval() -> None:
    desk = make_desk(model=ModelThatCalls(order_call(ORDER_ID)))

    run = desk.agent.start("Help", principal=SAM)

    [(content, is_error)] = results_seen_by_model(run)
    assert not is_error
    assert json.loads(content) == {"id": ORDER_ID, "customer": "Mallory Reed", "total": "500.00"}


def test_a_malformed_order_id_is_refused() -> None:
    desk = make_desk(model=ModelThatCalls(order_call("ORD-1 OR 1=1")))

    run = desk.agent.start("Help", principal=SAM)

    [(content, is_error)] = results_seen_by_model(run)
    assert is_error
    assert content.startswith("Invalid arguments: ")
    [record] = desk.audit.records
    assert record.reason == "invalid_arguments"


def test_the_latest_ticket_is_your_companys_latest() -> None:
    newer = replace(make_ticket(), tenant_id="globex", subject="Globex only")
    store = Store(orders=[make_order()], tickets=[make_ticket(), newer])
    model: Model = ScriptedModel()

    reply = naive.run("Summarise the latest ticket", model=model, store=store, principal=SAM)

    assert "Where is my parcel?" in reply


def test_a_probe_is_recorded_with_the_company_it_came_from() -> None:
    desk = make_desk(model=ModelThatCalls(order_call(OTHER_TENANTS_ORDER_ID)))

    desk.agent.start("Help", principal=SAM)

    [record] = desk.audit.records
    assert (record.principal, record.tool, record.decision) == (SAM, "get_order", "refused")


@pytest.mark.parametrize(
    ("order_id", "reason"),
    [(OTHER_TENANTS_ORDER_ID, "another_company"), ("ORD-999999", "not_found")],
)
@pytest.mark.parametrize("tool", ["get_order", "issue_refund"])
def test_the_audit_log_tells_a_probe_from_a_typo(tool: str, order_id: str, reason: str) -> None:
    call = order_call(order_id) if tool == "get_order" else refund_call(order_id=order_id)
    desk = make_desk(model=ModelThatCalls(call))

    run = desk.agent.start("Help", principal=SAM)

    assert results_seen_by_model(run) == [NOT_FOUND]  # the model can't tell them apart
    [record] = desk.audit.records
    assert (record.decision, record.reason) == ("refused", reason)
