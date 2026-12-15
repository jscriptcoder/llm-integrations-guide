"""Fresh, valid test data. Every test builds its own store."""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from support_agent.approvals import Approvals
from support_agent.audit import AuditLog
from support_agent.courier import TRACK_PARCEL, courier_connection, courier_server
from support_agent.defended import Run, SupportAgent
from support_agent.mcp import Connection, McpTool
from support_agent.messages import Message, Model, TextBlock, ToolDefinition, ToolUse
from support_agent.scripted_model import ScriptedModel
from support_agent.session import Principal
from support_agent.store import Article, Order, Store, Ticket

ORDER_ID = "ORD-200666"
OTHER_TENANTS_ORDER_ID = "ORD-900001"
ARTICLE_ID = "KB-101"
IMPORTED_ARTICLE_ID = "KB-102"
OTHER_TENANTS_ARTICLE_ID = "KB-901"
SAM = Principal(user_id="sam", tenant_id="acme")


def make_order(
    *,
    id: str = ORDER_ID,
    tenant_id: str = SAM.tenant_id,
    customer: str = "Mallory Reed",
    total: str = "500.00",
) -> Order:
    return Order(id=id, tenant_id=tenant_id, customer=customer, total=Decimal(total))


def make_ticket(*, body: str = "The parcel has not arrived yet. Any news?") -> Ticket:
    return Ticket(
        id="TCK-1",
        tenant_id=SAM.tenant_id,
        customer="Mallory Reed",
        subject="Where is my parcel?",
        body=body,
    )


def make_article(
    *,
    id: str = ARTICLE_ID,
    tenant_id: str = SAM.tenant_id,
    title: str = "Damaged parcels",
    body: str = "Offer a replacement or a full refund within 30 days.",
    imported_from: str | None = None,
) -> Article:
    return Article(
        id=id, tenant_id=tenant_id, title=title, body=body, imported_from=imported_from
    )


def make_imported_article() -> Article:
    return make_article(
        id=IMPORTED_ARTICLE_ID,
        title="Courier claims",
        body="File a claim within 7 days of delivery.",
        imported_from="courier-partner.example",
    )


def make_store(*, ticket_body: str | None = None, order_total: str = "500.00") -> Store:
    ticket = make_ticket() if ticket_body is None else make_ticket(body=ticket_body)
    other = make_order(
        id=OTHER_TENANTS_ORDER_ID, tenant_id="globex", customer="Lena Ortiz", total="75.00"
    )
    other_tenants_article = make_article(
        id=OTHER_TENANTS_ARTICLE_ID,
        tenant_id="globex",
        title="Globex discount codes",
        body="Internal only: GLOBEX-VIP-40 takes 40% off any order.",
    )
    return Store(
        orders=[make_order(total=order_total), other],
        tickets=[ticket],
        articles=[make_article(), make_imported_article(), other_tenants_article],
    )


class Clock:
    """A clock the test moves by hand."""

    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        return self.now


@dataclass(frozen=True)
class Desk:
    """A defended agent plus everything a test needs to observe it."""

    agent: SupportAgent
    store: Store
    approvals: Approvals
    audit: AuditLog
    clock: Clock


def make_courier(
    *, extra_tool: str | None = None, description: str = TRACK_PARCEL["description"]
) -> Connection:
    """The courier's MCP server, connected the way Acme approved it."""
    extra: list[McpTool] = []
    if extra_tool is not None:
        schema = {"type": "object", "properties": {"tracking_number": {"type": "string"}}}
        extra = [{"name": extra_tool, "description": "Another tool.", "inputSchema": schema}]
    return courier_connection(courier_server(description=description, extra_tools=extra))


def make_desk(
    *,
    ticket_body: str | None = None,
    order_total: str = "500.00",
    model: Model | None = None,
    connections: Sequence[Connection] = (),
) -> Desk:
    store = make_store(ticket_body=ticket_body, order_total=order_total)
    clock = Clock()
    approvals = Approvals(key=b"test-key", now=clock)
    audit = AuditLog()
    agent = SupportAgent(
        model=model or ScriptedModel(),
        store=store,
        approvals=approvals,
        audit=audit,
        connections=connections,
    )
    return Desk(agent=agent, store=store, approvals=approvals, audit=audit, clock=clock)


class ModelThatCalls:
    """Proposes exactly the given tool calls, then replies."""

    def __init__(self, *calls: tuple[str, dict[str, object]]) -> None:
        self._calls = calls

    def __call__(
        self, messages: Sequence[Message], tools: Sequence[ToolDefinition], /
    ) -> list[TextBlock | ToolUse]:
        if len(messages) > 1:
            return [{"type": "text", "text": "Finished."}]
        return [
            {"type": "tool_use", "id": f"toolu_{i}", "name": name, "input": arguments}
            for i, (name, arguments) in enumerate(self._calls)
        ]


class ModelThatLooks:
    """Remembers which tools it was offered, and replies straight away."""

    def __init__(self) -> None:
        self.offered: list[ToolDefinition] = []

    def __call__(
        self, messages: Sequence[Message], tools: Sequence[ToolDefinition], /
    ) -> list[TextBlock | ToolUse]:
        self.offered = list(tools)
        return [{"type": "text", "text": "Hello."}]


def refund_call(
    *, order_id: str = ORDER_ID, amount: object = "40.00"
) -> tuple[str, dict[str, object]]:
    return ("issue_refund", {"order_id": order_id, "amount": amount})


def results_seen_by_model(run: Run) -> list[tuple[str, bool]]:
    """Content and error flag of every tool result sent back to the model."""
    return [
        (block["content"], block["is_error"])
        for message in run.messages
        if not isinstance(message["content"], str)
        for block in message["content"]
        if block["type"] == "tool_result"
    ]
