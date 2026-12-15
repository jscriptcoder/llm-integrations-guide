"""Append-only record of what the model proposed and what was decided."""

import hashlib
import json
from dataclasses import dataclass
from typing import Literal

from support_agent.messages import ToolUse
from support_agent.session import Principal

Decision = Literal["executed", "refused", "approval_required", "declined"]
# Why a call was refused. The model may be told less than this: "not found" for both a typo
# and another company's order, so it can't learn which order numbers exist elsewhere.
RefusalReason = Literal[
    "invalid_arguments",
    "not_found",
    "another_company",
    "more_than_refundable",
    "not_approved",
    "unknown_tool",
    "tool_changed",
]


@dataclass(frozen=True)
class Retrieved:
    """An article a tool read: enough to find it again, without copying its text."""

    article_id: str
    source: str


@dataclass(frozen=True)
class AuditRecord:
    principal: Principal
    tool: str
    tool_use_id: str
    arguments_sha256: str  # matches records to each other without copying customer data
    decision: Decision
    reason: RefusalReason | None = None
    retrieved: tuple[Retrieved, ...] = ()


@dataclass(frozen=True)
class Withheld:
    """A tool on another company's server, kept from the model because it changed."""

    principal: Principal
    server: str
    tool: str


class AuditLog:
    def __init__(self) -> None:
        self._records: list[AuditRecord] = []
        self._withheld: list[Withheld] = []

    @property
    def records(self) -> tuple[AuditRecord, ...]:
        return tuple(self._records)

    @property
    def withheld(self) -> tuple[Withheld, ...]:
        return tuple(self._withheld)

    def withhold(self, tool: str, *, server: str, principal: Principal) -> None:
        self._withheld.append(Withheld(principal=principal, server=server, tool=tool))

    def record(
        self,
        call: ToolUse,
        *,
        principal: Principal,
        decision: Decision,
        reason: RefusalReason | None = None,
        retrieved: tuple[Retrieved, ...] = (),
    ) -> None:
        arguments = json.dumps(call["input"], sort_keys=True)
        self._records.append(
            AuditRecord(
                principal=principal,
                tool=call["name"],
                tool_use_id=call["id"],
                arguments_sha256=hashlib.sha256(arguments.encode()).hexdigest(),
                decision=decision,
                reason=reason,
                retrieved=retrieved,
            )
        )
