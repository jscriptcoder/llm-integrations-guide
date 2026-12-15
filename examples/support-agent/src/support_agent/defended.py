"""The same agent loop, with every tool call routed through the executor."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Literal

from support_agent.approvals import Approvals, PendingAction
from support_agent.audit import AuditLog
from support_agent.executor import Executor
from support_agent.mcp import Connection
from support_agent.messages import Message, Model, ToolDefinition, ToolResult, text_of, tool_uses
from support_agent.session import Principal
from support_agent.store import Store
from support_agent.tools import ACME_TOOLS

MAX_STEPS = 10


@dataclass(frozen=True)
class Run:
    """A conversation that can be stored while it waits for a person."""

    principal: Principal
    messages: tuple[Message, ...]
    status: Literal["running", "awaiting_approval", "done", "failed"] = "running"
    outcomes: tuple[ToolResult | PendingAction, ...] = ()
    reply: str = ""

    @property
    def pending(self) -> tuple[PendingAction, ...]:
        return tuple(o for o in self.outcomes if isinstance(o, PendingAction))

    @property
    def steps(self) -> int:
        return sum(message["role"] == "assistant" for message in self.messages)


class SupportAgent:
    def __init__(
        self,
        *,
        model: Model,
        store: Store,
        approvals: Approvals,
        audit: AuditLog,
        tools: Sequence[ToolDefinition] = ACME_TOOLS,
        connections: Sequence[Connection] = (),
    ) -> None:
        self._model = model
        self._tools = tools
        self._executor = Executor(
            store=store, approvals=approvals, audit=audit, connections=connections
        )

    def start(self, request: str, *, principal: Principal) -> Run:
        return self._advance(
            Run(principal=principal, messages=({"role": "user", "content": request},))
        )

    def resume(self, run: Run, *, approved: Mapping[str, str]) -> Run:
        """Continue a paused run. Any action without an approval token is declined."""
        if run.status != "awaiting_approval":
            raise ValueError("this run is not waiting for approval")
        results = [
            self._settle(run, outcome, approved) if isinstance(outcome, PendingAction) else outcome
            for outcome in run.outcomes
        ]
        return self._advance(_with_results(run, results))

    def _settle(self, run: Run, action: PendingAction, approved: Mapping[str, str]) -> ToolResult:
        token = approved.get(action.call["id"])
        if token is None:
            return self._executor.decline(action.call, principal=run.principal)
        return self._executor.execute_approved(action.call, principal=run.principal, approval=token)

    def _advance(self, run: Run) -> Run:
        tools = [*self._tools, *self._executor.third_party_tools(run.principal)]
        while run.steps < MAX_STEPS:
            content = self._model(run.messages, tools)
            run = replace(run, messages=(*run.messages, {"role": "assistant", "content": content}))
            calls = tool_uses(content)
            if not calls:
                return replace(run, status="done", reply=text_of(content))
            outcomes = tuple(
                self._executor.execute(call, principal=run.principal) for call in calls
            )
            results = [o for o in outcomes if not isinstance(o, PendingAction)]
            if len(results) < len(outcomes):
                return replace(run, status="awaiting_approval", outcomes=outcomes)
            run = _with_results(run, results)
        return replace(run, status="failed")


def _with_results(run: Run, results: list[ToolResult]) -> Run:
    return replace(
        run,
        status="running",
        outcomes=(),
        messages=(*run.messages, {"role": "user", "content": results}),
    )
