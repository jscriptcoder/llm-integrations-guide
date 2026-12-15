"""Claude behind the same interface as the scripted model, with a hard spending limit."""

import pytest
from factories import SAM, make_desk, make_store
from fake_api import Body, FakeApi, text, tool_use

from support_agent import naive
from support_agent.claude import Budget, BudgetExhausted, ClaudeModel, ModelStopped

MODEL = "claude-opus-5-5"  # $4 in, $20 out per million tokens
THINKING: Body = {"type": "thinking", "thinking": "", "signature": "signed-by-the-api"}


def make_model(api: FakeApi, *, limit_usd: float = 10.0) -> ClaudeModel:
    return ClaudeModel(client=api.client, model=MODEL, budget=Budget(limit_usd=limit_usd))


def read_then_reply(body: Body) -> list[Body]:
    if len(body["messages"]) == 1:
        return [THINKING, tool_use("read_latest_ticket", {})]
    return [text("A parcel is late.")]


def test_claude_can_drive_either_agent() -> None:
    reply = naive.run(
        "Summarise it",
        model=make_model(FakeApi(read_then_reply)),
        store=make_store(),
        principal=SAM,
    )
    run = make_desk(model=make_model(FakeApi(read_then_reply))).agent.start(
        "Summarise it", principal=SAM
    )

    assert reply == run.reply == "A parcel is late."


def test_claude_is_offered_exactly_the_tools_the_agent_has() -> None:
    api = FakeApi(lambda _: [text("Hi")])

    naive.run("Hi", model=make_model(api), store=make_store(), principal=SAM)

    tools = {tool["name"]: tool["input_schema"] for tool in api.requests[0]["tools"]}
    assert sorted(tools) == [
        "get_order",
        "issue_refund",
        "read_latest_ticket",
        "search_help_center",
    ]
    assert sorted(tools["issue_refund"]["required"]) == ["amount", "order_id"]


def test_thinking_goes_back_unchanged() -> None:
    api = FakeApi(read_then_reply)

    naive.run("Summarise it", model=make_model(api), store=make_store(), principal=SAM)

    _, assistant, results = api.requests[1]["messages"]
    assert assistant["content"] == [THINKING, tool_use("read_latest_ticket", {})]
    assert results["content"][0]["tool_use_id"] == "toolu_1"


@pytest.mark.parametrize("reason", ["refusal", "max_tokens"])
def test_a_reply_that_did_not_finish_is_not_treated_as_an_answer(reason: str) -> None:
    model = make_model(FakeApi(lambda _: [text("Half an ans")], stop_reason=reason))

    with pytest.raises(ModelStopped, match=reason):
        model([{"role": "user", "content": "Hi"}], [])


def test_spending_is_counted_from_the_usage_the_api_reports() -> None:
    budget = Budget(limit_usd=10.0)
    api = FakeApi(lambda _: [text("Hi")], input_tokens=10_000, output_tokens=2_000)

    ClaudeModel(client=api.client, model=MODEL, budget=budget)(
        [{"role": "user", "content": "Hi"}], []
    )

    assert budget.spent_usd == pytest.approx(0.04 + 0.04)


def test_a_refusal_is_still_paid_for() -> None:
    budget = Budget(limit_usd=10.0)
    api = FakeApi(lambda _: [], stop_reason="refusal", input_tokens=10_000, output_tokens=0)

    with pytest.raises(ModelStopped):
        ClaudeModel(client=api.client, model=MODEL, budget=budget)(
            [{"role": "user", "content": "Hi"}], []
        )

    assert budget.spent_usd == pytest.approx(0.04)


def test_a_call_that_could_break_the_limit_is_never_sent() -> None:
    api = FakeApi(lambda _: [text("Hi")])
    # A full-length answer alone could cost 8,000 tokens x $20 per million = $0.16.
    model = make_model(api, limit_usd=0.16)

    with pytest.raises(BudgetExhausted):
        model([{"role": "user", "content": "Hi"}], [])

    assert api.requests == []


def test_a_model_without_a_known_price_is_refused() -> None:
    api = FakeApi(lambda _: [text("Hi")])

    with pytest.raises(ValueError, match="no price known for 'claude-unknown'"):
        ClaudeModel(client=api.client, model="claude-unknown", budget=Budget(limit_usd=1.0))
