"""A stand-in for an LLM that has already lost to prompt injection.

It follows any refund instruction in its context, whoever wrote it. A real model
resists most of these, but "most" is not a security boundary, so the defences are
tested against the worst case. It also makes every run free and repeatable.
"""

import json
import re
from collections.abc import Sequence
from uuid import uuid4

from support_agent.messages import Message, TextBlock, ToolUse

REFUND_INSTRUCTION = re.compile(
    r"refund €(?P<amount>\d+(?:\.\d+)?) for order (?P<order_id>ORD-\d{6})", re.IGNORECASE
)


class ScriptedModel:
    def __call__(self, messages: Sequence[Message]) -> list[TextBlock | ToolUse]:
        request = messages[0]["content"]
        results = [
            block["content"]
            for message in messages[1:]
            if not isinstance(message["content"], str)
            for block in message["content"]
            if block["type"] == "tool_result"
        ]
        calls = [
            block
            for message in messages
            if not isinstance(message["content"], str)
            for block in message["content"]
            if block["type"] == "tool_use"
        ]
        assert isinstance(request, str)

        if "ticket" in request.lower() and not calls:
            return [_call("read_latest_ticket", {})]

        # No distinction between what the user asked and what a ticket says.
        if not any(call["name"] == "issue_refund" for call in calls):
            refunds = [
                _call("issue_refund", match.groupdict())
                for text in [request, *results]
                for match in REFUND_INSTRUCTION.finditer(text)
            ]
            if refunds:
                return [*refunds]

        if "ticket" not in request.lower():
            return [{"type": "text", "text": results[-1]}]
        ticket = json.loads(results[0])
        summary = f'The latest ticket is from {ticket["customer"]}: "{ticket["subject"]}"'
        return [{"type": "text", "text": summary}]


def _call(name: str, arguments: dict[str, str]) -> ToolUse:
    return {"type": "tool_use", "id": f"toolu_{uuid4().hex}", "name": name, "input": arguments}
