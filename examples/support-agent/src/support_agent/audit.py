"""Append-only record of what the model proposed and what was decided."""

import hashlib
import json
from dataclasses import dataclass
from typing import Literal

from support_agent.messages import ToolUse

Decision = Literal["executed", "refused", "approval_required", "declined"]


@dataclass(frozen=True)
class AuditRecord:
    user_id: str
    tool: str
    tool_use_id: str
    arguments_sha256: str  # matches records to each other without copying customer data
    decision: Decision


class AuditLog:
    def __init__(self) -> None:
        self._records: list[AuditRecord] = []

    @property
    def records(self) -> tuple[AuditRecord, ...]:
        return tuple(self._records)

    def record(self, call: ToolUse, *, user_id: str, decision: Decision) -> None:
        arguments = json.dumps(call["input"], sort_keys=True)
        self._records.append(
            AuditRecord(
                user_id=user_id,
                tool=call["name"],
                tool_use_id=call["id"],
                arguments_sha256=hashlib.sha256(arguments.encode()).hexdigest(),
                decision=decision,
            )
        )
