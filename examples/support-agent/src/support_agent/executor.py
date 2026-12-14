"""The security boundary: the model proposes calls, this decides and performs them."""

import json
from dataclasses import asdict
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from support_agent.approvals import Approvals, PendingAction
from support_agent.audit import AuditLog, Decision
from support_agent.messages import ToolResult, ToolUse, tool_result
from support_agent.store import Store


class RefundArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: str = Field(pattern=r"^ORD-[0-9]{6}$")
    amount: Decimal = Field(gt=0, decimal_places=2)


class Executor:
    def __init__(self, *, store: Store, approvals: Approvals, audit: AuditLog) -> None:
        self._store = store
        self._approvals = approvals
        self._audit = audit

    def execute(self, call: ToolUse, *, user_id: str) -> ToolResult | PendingAction:
        """Run a call that is safe alone, refuse a forbidden one, or ask for approval."""
        outcome = self._decide(call, user_id)
        self._audit.record(call, user_id=user_id, decision=_decision(outcome))
        return outcome

    def execute_approved(self, call: ToolUse, *, user_id: str, approval: str) -> ToolResult:
        """Run a call a person approved, after checking every rule again."""
        result = self._decide_approved(call, user_id, approval)
        self._audit.record(call, user_id=user_id, decision=_decision(result))
        return result

    def decline(self, call: ToolUse, *, user_id: str) -> ToolResult:
        self._audit.record(call, user_id=user_id, decision="declined")
        return _refuse(call, "The employee declined this action.")

    def _decide(self, call: ToolUse, user_id: str) -> ToolResult | PendingAction:
        match call["name"]:
            case "read_latest_ticket":
                ticket = asdict(self._store.latest_ticket())
                return tool_result(call, json.dumps(ticket, ensure_ascii=False))
            case "issue_refund":
                return self._review_refund(call, user_id)
            case _:
                return _refuse(call, "Unknown tool.")

    def _decide_approved(self, call: ToolUse, user_id: str, approval: str) -> ToolResult:
        if self._store.has_refund(call["id"]):
            return tool_result(call, "Refund issued.")
        review = self._review_refund(call, user_id)
        if not isinstance(review, PendingAction):
            return review
        if not self._approvals.is_valid(approval, review):
            return _refuse(call, "This action was not approved.")
        args = RefundArgs.model_validate(call["input"])
        self._store.issue_refund(args.order_id, args.amount, idempotency_key=call["id"])
        return tool_result(call, "Refund issued.")

    def _review_refund(self, call: ToolUse, user_id: str) -> ToolResult | PendingAction:
        try:
            args = RefundArgs.model_validate(call["input"])
        except ValidationError as error:
            return _refuse(call, f"Invalid arguments: {_explain(error)}")
        order = self._store.order(args.order_id)
        if order is None:
            return _refuse(call, "Not found.")
        if args.amount > self._store.refundable(order):
            return _refuse(call, "The amount is more than what is left to refund on this order.")
        # Money moves, so this is never the model's decision alone.
        return PendingAction(
            call=call,
            user_id=user_id,
            effect=(
                f"Refund €{args.amount:.2f} to {order.customer} for order {order.id} "
                f"(order total €{order.total:.2f})"
            ),
        )


def _decision(outcome: ToolResult | PendingAction) -> Decision:
    if isinstance(outcome, PendingAction):
        return "approval_required"
    return "refused" if outcome["is_error"] else "executed"


def _refuse(call: ToolUse, reason: str) -> ToolResult:
    return tool_result(call, reason, is_error=True)


def _explain(error: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(part) for part in item['loc'])}: {item['msg']}" for item in error.errors()
    )
