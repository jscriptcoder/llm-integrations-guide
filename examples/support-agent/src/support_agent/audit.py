"""Append-only record of what the model proposed and what was decided."""

import hashlib
import json
from dataclasses import dataclass
from typing import Literal

from support_agent.messages import ToolUse
from support_agent.session import Principal

Decision = Literal["executed", "refused", "approval_required", "declined"]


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
    retrieved: tuple[Retrieved, ...] = ()


class AuditLog:
    def __init__(self) -> None:
        self._records: list[AuditRecord] = []

    @property
    def records(self) -> tuple[AuditRecord, ...]:
        return tuple(self._records)

    def record(
        self,
        call: ToolUse,
        *,
        principal: Principal,
        decision: Decision,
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
                retrieved=retrieved,
            )
        )
