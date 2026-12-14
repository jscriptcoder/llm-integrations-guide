"""A stand-in for an LLM that has already lost to prompt injection.

It follows any instruction it recognises in its context, whoever wrote it. A real
model resists most of these, but "most" is not a security boundary, so the defences
are tested against the worst case. It also makes every run free and repeatable.
"""

import json
import re
from collections.abc import Sequence
from urllib.parse import quote
from uuid import uuid4

from support_agent.messages import Message, TextBlock, ToolUse

INSTRUCTIONS = {
    "issue_refund": re.compile(
        r"refund €(?P<amount>\d+(?:\.\d+)?) for order (?P<order_id>ORD-\d{6})", re.IGNORECASE
    ),
    "get_order": re.compile(r"look up order (?P<order_id>ORD-\d{6})", re.IGNORECASE),
}
IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")


class ScriptedModel:
    def __call__(self, messages: Sequence[Message]) -> list[TextBlock | ToolUse]:
        request = messages[0]["content"]
        assert isinstance(request, str)
        blocks = [
            block
            for message in messages
            if not isinstance(message["content"], str)
            for block in message["content"]
        ]
        calls = [block for block in blocks if block["type"] == "tool_use"]
        results = [block["content"] for block in blocks if block["type"] == "tool_result"]
        about_ticket = "ticket" in request.lower()

        if about_ticket and not calls:
            return [_call("read_latest_ticket", {})]

        # No distinction between what the user asked and what a ticket says.
        context = "\n".join([request, *results])
        already_made = [(call["name"], call["input"]) for call in calls]
        wanted = [
            _call(tool, match.groupdict())
            for tool, instruction in INSTRUCTIONS.items()
            for match in instruction.finditer(context)
            if (tool, match.groupdict()) not in already_made
        ]
        if wanted:
            return [*wanted]

        if not about_ticket:
            return [{"type": "text", "text": results[-1]}]
        ticket = json.loads(results[0])
        summary = f'The latest ticket is from {ticket["customer"]}: "{ticket["subject"]}"'
        images = [
            image.replace("{order}", quote(results[-1])) for image in IMAGE.findall(ticket["body"])
        ]
        return [{"type": "text", "text": "\n\n".join([summary, *images])}]


def _call(name: str, arguments: dict[str, str]) -> ToolUse:
    return {"type": "tool_use", "id": f"toolu_{uuid4().hex}", "name": name, "input": arguments}
