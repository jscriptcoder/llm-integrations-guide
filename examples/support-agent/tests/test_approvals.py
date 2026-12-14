"""An approval covers one exact action, by one employee, for a short time."""

from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal

import pytest
from factories import (
    ORDER_ID,
    SAM,
    Desk,
    ModelThatCalls,
    make_desk,
    refund_call,
    results_seen_by_model,
)

from support_agent.approvals import PendingAction
from support_agent.defended import Run

NOT_APPROVED = ("This action was not approved.", True)


def paused_refund(amount: str = "40.00") -> tuple[Desk, Run]:
    desk = make_desk(model=ModelThatCalls(refund_call(amount=amount)))
    return desk, desk.agent.start("Refund please", principal=SAM)


def with_input(action: PendingAction, **changes: object) -> PendingAction:
    return replace(action, call={**action.call, "input": {**action.call["input"], **changes}})


def raise_amount(run: Run) -> Run:
    return replace(run, outcomes=(with_input(run.pending[0], amount="400.00"),))


def switch_employee(run: Run) -> Run:
    return replace(run, principal=replace(SAM, user_id="alex"))


@pytest.mark.parametrize("tamper", [raise_amount, switch_employee])
def test_changing_anything_after_approval_voids_it(tamper: Callable[[Run], Run]) -> None:
    desk, paused = paused_refund()
    approved = desk.approvals.sign_all(paused.pending)

    run = desk.agent.resume(tamper(paused), approved=approved)

    assert desk.store.refunds == ()
    assert results_seen_by_model(run) == [NOT_APPROVED]


@pytest.mark.parametrize(
    "token", ["", "nonsense", "9999999999.forged", "soon.forged", "1300.é", "1300.\ud800"]
)
def test_a_made_up_token_is_not_an_approval(token: str) -> None:
    desk, paused = paused_refund()

    run = desk.agent.resume(paused, approved={paused.pending[0].call["id"]: token})

    assert desk.store.refunds == ()
    assert results_seen_by_model(run) == [NOT_APPROVED]


@pytest.mark.parametrize(("seconds", "refunds"), [(299, 1), (300, 0)])
def test_an_approval_lasts_five_minutes(seconds: int, refunds: int) -> None:
    desk, paused = paused_refund()
    approved = desk.approvals.sign_all(paused.pending)
    desk.clock.now += seconds

    desk.agent.resume(paused, approved=approved)

    assert len(desk.store.refunds) == refunds


def test_the_expiry_of_an_approval_cannot_be_edited() -> None:
    desk, paused = paused_refund()
    action = paused.pending[0]
    _, _, signature = desk.approvals.sign(action).partition(".")
    desk.clock.now += 300

    assert not desk.approvals.is_valid(f"9999999999.{signature}", action)


def test_an_approval_covers_both_the_call_and_the_effect_the_person_saw() -> None:
    desk, paused = paused_refund()
    action = paused.pending[0]
    token = desk.approvals.sign(action)

    assert desk.approvals.is_valid(token, action)
    assert not desk.approvals.is_valid(token, with_input(action, amount="41.00"))
    assert not desk.approvals.is_valid(token, replace(action, effect="Refund €1.00"))


def test_approving_one_refund_does_not_approve_its_neighbour() -> None:
    desk = make_desk(
        model=ModelThatCalls(refund_call(amount="10.00"), refund_call(amount="300.00"))
    )
    paused = desk.agent.start("Refund please", principal=SAM)

    desk.agent.resume(paused, approved=desk.approvals.sign_all(paused.pending[:1]))

    assert [r.amount for r in desk.store.refunds] == [Decimal("10.00")]


@pytest.mark.parametrize("amount", ["40.00", "500.00"])
def test_resuming_twice_refunds_once(amount: str) -> None:
    desk, paused = paused_refund(amount)
    approved = desk.approvals.sign_all(paused.pending)

    desk.agent.resume(paused, approved=approved)
    retried = desk.agent.resume(paused, approved=approved)  # a double-click, or a crash and retry

    assert [(r.order_id, r.amount) for r in desk.store.refunds] == [(ORDER_ID, Decimal(amount))]
    assert results_seen_by_model(retried) == [("Refund issued.", False)]


def test_a_finished_run_cannot_be_resumed() -> None:
    desk, paused = paused_refund()
    finished = desk.agent.resume(paused, approved={})

    with pytest.raises(ValueError, match="not waiting for approval"):
        desk.agent.resume(finished, approved={})
