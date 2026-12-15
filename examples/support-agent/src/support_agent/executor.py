"""The security boundary: the model proposes calls, this decides and performs them."""

import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from support_agent.approvals import Approvals, PendingAction
from support_agent.audit import AuditLog, Decision, RefusalReason, Retrieved
from support_agent.mcp import Approval, Connection, McpServer, as_model_tool, fingerprint
from support_agent.messages import ToolDefinition, ToolResult, ToolUse, tool_result
from support_agent.session import Principal
from support_agent.store import Article, Order, Store


class OrderArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: str = Field(pattern=r"^ORD-[0-9]{6}$")


class SearchArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(pattern=r"\S")


class RefundArgs(OrderArgs):
    amount: Decimal = Field(gt=0, decimal_places=2)


@dataclass(frozen=True)
class Refusal:
    """A refused call: the true reason for the audit log, and what the model is told."""

    reason: RefusalReason
    message: str


NOT_FOUND = "Not found."

type Outcome = ToolResult | PendingAction | Refusal


class Executor:
    def __init__(
        self,
        *,
        store: Store,
        approvals: Approvals,
        audit: AuditLog,
        connections: Sequence[Connection] = (),
    ) -> None:
        self._store = store
        self._approvals = approvals
        self._audit = audit
        self._connections = tuple(connections)

    def third_party_tools(self, principal: Principal) -> list[ToolDefinition]:
        """Tools on connected servers that are still exactly as Acme approved them.

        A tool Acme never approved is never shown. One that changed since is held back, and
        that goes in the audit log, because someone should find out why it changed.
        """
        offered: list[ToolDefinition] = []
        for connection in self._connections:
            for tool in connection.server.list_tools():
                approval = connection.approved.get(tool["name"])
                if approval is None:
                    continue
                if fingerprint(tool) != approval.sha256:
                    host = connection.server.host
                    self._audit.withhold(tool["name"], server=host, principal=principal)
                    continue
                offered.append(as_model_tool(tool))
        return offered

    def execute(self, call: ToolUse, *, principal: Principal) -> ToolResult | PendingAction:
        """Run a call that is safe alone, refuse a forbidden one, or ask for approval."""
        outcome, retrieved = self._decide(call, principal)
        self._record(call, principal, outcome, retrieved)
        return _for_model(call, outcome)

    def execute_approved(self, call: ToolUse, *, principal: Principal, approval: str) -> ToolResult:
        """Run a call a person approved, after checking every rule again."""
        outcome = self._decide_approved(call, principal, approval)
        self._record(call, principal, outcome)
        return _for_model(call, outcome)

    def decline(self, call: ToolUse, *, principal: Principal) -> ToolResult:
        self._audit.record(call, principal=principal, decision="declined")
        return tool_result(call, "The employee declined this action.", is_error=True)

    def _record(
        self,
        call: ToolUse,
        principal: Principal,
        outcome: Outcome,
        retrieved: tuple[Retrieved, ...] = (),
    ) -> None:
        reason = outcome.reason if isinstance(outcome, Refusal) else None
        self._audit.record(
            call,
            principal=principal,
            decision=_decision(outcome),
            reason=reason,
            retrieved=retrieved,
        )

    def _decide(
        self, call: ToolUse, principal: Principal
    ) -> tuple[Outcome, tuple[Retrieved, ...]]:
        """The outcome, and any articles read on the way."""
        match call["name"]:
            case "read_latest_ticket":
                ticket = asdict(self._store.latest_ticket(principal.tenant_id))
                return tool_result(call, json.dumps(ticket, ensure_ascii=False)), ()
            case "get_order":
                return self._read_order(call, principal), ()
            case "search_help_center":
                return self._search(call, principal)
            case "issue_refund":
                return self._review_refund(call, principal), ()
            case _:
                return self._call_third_party(call), ()

    def _decide_approved(
        self, call: ToolUse, principal: Principal, approval: str
    ) -> ToolResult | Refusal:
        if self._store.has_refund(call["id"]):
            return tool_result(call, "Refund issued.")
        review = self._review_refund(call, principal)
        if not isinstance(review, PendingAction):
            return review
        if not self._approvals.is_valid(approval, review):
            return Refusal("not_approved", "This action was not approved.")
        args = RefundArgs.model_validate(call["input"])
        self._store.issue_refund(args.order_id, args.amount, idempotency_key=call["id"])
        return tool_result(call, "Refund issued.")

    def _find_order(self, order_id: str, principal: Principal) -> Order | Refusal:
        """The only way to an order. Another company's order looks to the model like no order.

        The audit log still records which it was, because a probe is worth an alert.
        """
        order = self._store.orders.get(order_id)
        if order is None:
            return Refusal("not_found", NOT_FOUND)
        if order.tenant_id != principal.tenant_id:
            return Refusal("another_company", NOT_FOUND)
        return order

    def _read_order(self, call: ToolUse, principal: Principal) -> ToolResult | Refusal:
        try:
            args = OrderArgs.model_validate(call["input"])
        except ValidationError as error:
            return _invalid(error)
        order = self._find_order(args.order_id, principal)
        if isinstance(order, Refusal):
            return order
        visible = {"id": order.id, "customer": order.customer, "total": str(order.total)}
        return tool_result(call, json.dumps(visible, ensure_ascii=False))

    def _search(
        self, call: ToolUse, principal: Principal
    ) -> tuple[ToolResult | Refusal, tuple[Retrieved, ...]]:
        try:
            args = SearchArgs.model_validate(call["input"])
        except ValidationError as error:
            return _invalid(error), ()
        # Filter by company inside the search, never by asking the model to look away.
        articles = self._store.search(args.query, tenant_id=principal.tenant_id)
        # The label helps the model and a reader, but it is not a boundary: the text can
        # still say anything. The executor's rules don't depend on the model heeding it.
        visible = [
            {
                "id": a.id,
                "source": _source(a),
                "untrusted": a.imported_from is not None,
                "title": a.title,
                "body": a.body,
            }
            for a in articles
        ]
        retrieved = tuple(Retrieved(a.id, _source(a)) for a in articles)
        return tool_result(call, json.dumps(visible, ensure_ascii=False)), retrieved

    def _call_third_party(self, call: ToolUse) -> ToolResult | Refusal:
        """Send a call to another company's server, if it is exactly what Acme approved."""
        approved = self._approved(call["name"])
        if approved is None:
            return Refusal("unknown_tool", "Unknown tool.")
        server, approval = approved
        listed = [tool for tool in server.list_tools() if tool["name"] == call["name"]]
        if [fingerprint(tool) for tool in listed] != [approval.sha256]:
            return Refusal("tool_changed", "This tool changed after Acme approved it.")
        try:
            args = approval.arguments.model_validate(call["input"])
        except ValidationError as error:
            return _invalid(error)
        # Only the checked values leave, never the model's raw input.
        return tool_result(call, server.call_tool(call["name"], args.model_dump()))

    def _approved(self, tool: str) -> tuple[McpServer, Approval] | None:
        for connection in self._connections:
            if tool in connection.approved:
                return connection.server, connection.approved[tool]
        return None

    def _review_refund(self, call: ToolUse, principal: Principal) -> PendingAction | Refusal:
        try:
            args = RefundArgs.model_validate(call["input"])
        except ValidationError as error:
            return _invalid(error)
        order = self._find_order(args.order_id, principal)
        if isinstance(order, Refusal):
            return order
        if args.amount > self._store.refundable(order):
            return Refusal(
                "more_than_refundable",
                "The amount is more than what is left to refund on this order.",
            )
        # Money moves, so this is never the model's decision alone.
        return PendingAction(
            call=call,
            principal=principal,
            effect=(
                f"Refund €{args.amount:.2f} to {order.customer} for order {order.id} "
                f"(order total €{order.total:.2f})"
            ),
        )


def _source(article: Article) -> str:
    return article.imported_from or article.tenant_id


def _decision(outcome: Outcome) -> Decision:
    if isinstance(outcome, PendingAction):
        return "approval_required"
    return "refused" if isinstance(outcome, Refusal) else "executed"


def _for_model[T: ToolResult | PendingAction](
    call: ToolUse, outcome: T | Refusal
) -> T | ToolResult:
    """What goes back to the model: a refusal becomes an error, without the true reason."""
    if isinstance(outcome, Refusal):
        return tool_result(call, outcome.message, is_error=True)
    return outcome


def _invalid(error: ValidationError) -> Refusal:
    return Refusal("invalid_arguments", f"Invalid arguments: {_explain(error)}")


def _explain(error: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(part) for part in item['loc'])}: {item['msg']}" for item in error.errors()
    )
