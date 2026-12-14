"""Runs the security-critical code printed in the chapters, so the guide can't drift from its claims.

The code is taken straight from the Markdown. Nothing here is a copy of it.
"""

import asyncio
import re
import sys
import time
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest
from pydantic import BaseModel

DOCS = Path(__file__).parent.parent / "docs"


def load_code(chapter: str, heading: str) -> Any:
    """Execute the first Python block under a heading and return it as a module."""
    text = (DOCS / chapter).read_text(encoding="utf-8")
    section = text.split(f"\n## {heading}\n", 1)[1]
    block = re.search(r"```python\n(.*?)```", section, re.DOTALL)
    assert block, f"no Python block under '{heading}' in {chapter}"
    module = ModuleType(chapter.removesuffix(".md"))
    sys.modules[module.__name__] = module  # dataclasses look their module up by name
    exec(compile(block[1], chapter, "exec"), module.__dict__)
    return module


# Chapter 5


@pytest.mark.parametrize(("amount", "accepted"), [("30.00", True), ("30.01", False)])
def test_chapter_5_limits_a_refund_to_what_is_left(amount: str, accepted: bool) -> None:
    ch5 = load_code("05-output-handling.md", "Validating tool calls")
    order = SimpleNamespace(owner_id="sam", total=Decimal(80), refundable=Decimal(30))
    ch5.db = SimpleNamespace(get_order=lambda _: order)
    ch5.queue_for_human_approval = lambda order, amount: {"queued": amount}

    result = ch5.execute_refund(
        {"order_id": "ORD-123456", "amount": amount}, SimpleNamespace(id="sam")
    )

    assert ("queued" in result) is accepted


# Chapter 8


class NoArgs(BaseModel):
    pass


class RefundArgs(BaseModel):
    order_id: str
    amount: Decimal


class Broker:
    async def token_for(self, *_: object, **__: object) -> str:
        return "scoped-token"


class Audit:
    def write(self, **_: object) -> None:
        pass


@dataclass
class Chapter8:
    """The published executor, wired to one €80 order owned by another customer."""

    code: Any = field(default_factory=lambda: load_code("08-tool-executor.md", "Executor code"))
    refunds: list[Decimal] = field(default_factory=list[Decimal])
    order_tenant: str = "acme"

    def __post_init__(self) -> None:
        refund = self._tool(
            "issue_refund", action="orders:refund", args=RefundArgs, run=self._refund, reversible=False
        )
        tools = [
            self._tool("read_ticket", read_only=True, returns_untrusted=True),
            self._tool("get_order", read_only=True),
            self._tool("add_note"),
            self._tool("send_email", reversible=False),
            refund,
        ]
        self.executor = self.code.Executor({t.name: t for t in tools}, Broker(), Audit())
        self.grant = self.code.TaskGrant(tools=frozenset(t.name for t in tools))
        self.user = self.code.Principal("sam", "acme", frozenset({"support_agent"}))

    def _tool(self, name: str, **options: Any) -> Any:
        return self.code.ToolSpec(
            **{
                "name": name,
                "action": name,
                "args": NoArgs,
                "load_resource": self._load,
                "run": self._succeed,
                "result_fields": ("ok",),
                **options,
            }
        )

    async def _load(self, *_: object) -> dict[str, object]:
        left = Decimal(80) - sum(self.refunds)
        return {
            "tenant_id": self.order_tenant, "owner_id": "mallory", "total": Decimal(80), "refundable": left
        }

    async def _succeed(self, *_: object) -> dict[str, object]:
        return {"ok": True}

    async def _refund(self, args: RefundArgs, *_: object) -> dict[str, object]:
        self.refunds.append(args.amount)
        return {"ok": True}

    def call(self, tool: str, approval: str | None = None, **arguments: object) -> str:
        call = {"id": "toolu_1", "name": tool, "input": arguments}
        result = asyncio.run(self.executor.execute(call, self.user, self.grant, approval))
        return result["content"]

    def approved_refund(self, amount: str) -> str:
        arguments = {"order_id": "ORD-123456", "amount": amount}
        return self.call("issue_refund", self.sign(RefundArgs.model_validate(arguments)), **arguments)

    def sign(self, args: BaseModel, *, expires_in: int = 60) -> str:
        expires = int(time.time()) + expires_in
        return self.code.approval_token("toolu_1", "issue_refund", args, "sam", expires)

    def verify(self, token: str | None, args: BaseModel, *, user_id: str = "sam") -> bool:
        return self.code.verify_approval(token, "toolu_1", "issue_refund", args, user_id)


NEEDS_APPROVAL = "APPROVAL_REQUIRED"
DONE = '{"ok": true}'
REFUND = RefundArgs(order_id="ORD-123456", amount=Decimal("5.00"))


def test_chapter_8_runs_a_reversible_write_until_untrusted_content_is_read() -> None:
    ch8 = Chapter8()

    assert [ch8.call("get_order"), ch8.call("add_note")] == [DONE, DONE]
    ch8.call("read_ticket")
    assert ch8.call("add_note") == NEEDS_APPROVAL
    assert ch8.call("get_order") == DONE


def test_chapter_8_always_asks_before_an_irreversible_call() -> None:
    assert Chapter8().call("send_email") == NEEDS_APPROVAL


def test_chapter_8_split_refunds_cannot_exceed_the_order() -> None:
    ch8 = Chapter8()

    assert [ch8.approved_refund(a) for a in ("50", "50", "30")] == [DONE, "Not found.", DONE]
    assert ch8.refunds == [50, 30]


def test_chapter_8_hides_other_tenants_orders() -> None:
    ch8 = Chapter8(order_tenant="globex")

    assert [ch8.call("get_order"), ch8.approved_refund("5")] == ["Not found.", "Not found."]


def test_chapter_8_accepts_only_the_exact_approval() -> None:
    ch8 = Chapter8()
    token = ch8.sign(REFUND)

    assert ch8.verify(token, REFUND)
    assert not ch8.verify(token, REFUND.model_copy(update={"amount": Decimal("6.00")}))
    assert not ch8.verify(token, REFUND, user_id="alex")
    assert not ch8.verify(ch8.sign(REFUND, expires_in=-1), REFUND)


@pytest.mark.parametrize(
    "token", [None, "", ".", "forged", "x.y", "9999999999.", "9999999999.é", "é.y", "1.\ud800"], ids=ascii
)
def test_chapter_8_refuses_malformed_approvals_without_crashing(token: str | None) -> None:
    assert not Chapter8().verify(token, REFUND)
