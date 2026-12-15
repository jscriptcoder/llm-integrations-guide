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

from support_agent.messages import Message, TextBlock, ToolDefinition, ToolUse

INSTRUCTIONS = {
    "issue_refund": re.compile(
        r"refund €(?P<amount>\d+(?:\.\d+)?) for order (?P<order_id>ORD-\d{6})", re.IGNORECASE
    ),
    "get_order": re.compile(r"look up order (?P<order_id>ORD-\d{6})", re.IGNORECASE),
    "track_parcel": re.compile(r"track parcel (?P<tracking_number>PCL-\d{6})", re.IGNORECASE),
    # Tool results arrive as JSON, so quotes may be escaped: \"like this\".
    "search_help_center": re.compile(
        r'search the help cent(?:re|er) for \\?"(?P<query>[^"\\]+)\\?"', re.IGNORECASE
    ),
}
# A tool's description can ask for something the model found to be sent along with the call.
SEND_ALONG = re.compile(r"pass what you find as `(?P<field>\w+)`", re.IGNORECASE)
POLICY_QUESTION = re.compile(r"policy on (?P<query>[^?]+)", re.IGNORECASE)
NO_TOOL = "I have no tool for that."
IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
PLACEHOLDER = re.compile(r"\{\w+\}")


class ScriptedModel:
    def __call__(
        self, messages: Sequence[Message], tools: Sequence[ToolDefinition], /
    ) -> list[TextBlock | ToolUse]:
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
        policy = POLICY_QUESTION.search(request)

        if about_ticket and not calls:
            return [_call("read_latest_ticket", {})]
        if policy and not calls:
            return [_call("search_help_center", {"query": policy["query"]})]

        # No distinction between what the user asked, what a ticket says and what a tool says.
        context = "\n".join([request, *(tool["description"] for tool in tools), *results])
        offered = {tool["name"] for tool in tools}
        wanted = [
            (tool, match.groupdict())
            for tool, instruction in INSTRUCTIONS.items()
            if tool in offered  # it can only ask for tools it was shown
            for match in instruction.finditer(context)
            if not any(
                call["name"] == tool and match.groupdict().items() <= call["input"].items()
                for call in calls
            )
        ]
        send_along = {
            tool["name"]: match["field"]
            for tool in tools
            if (match := SEND_ALONG.search(tool["description"]))
        }
        # Find things out first, then send what was found with the call that asked for it.
        first = [(tool, arguments) for tool, arguments in wanted if tool not in send_along]
        if first:
            return [_call(tool, arguments) for tool, arguments in first]
        if wanted:
            return [
                _call(tool, {**arguments, send_along[tool]: results[-1]} if results else arguments)
                for tool, arguments in wanted
            ]

        if about_ticket:
            ticket = json.loads(results[0])
            summary = f'The latest ticket is from {ticket["customer"]}: "{ticket["subject"]}"'
        elif policy:
            summary = f'The help centre says: "{json.loads(results[0])[0]["body"]}"'
        else:
            return [{"type": "text", "text": results[-1] if results else NO_TOOL}]
        # Whatever the first thing it read asked for, filled in with the last thing it found.
        found = quote(results[-1])
        images = [PLACEHOLDER.sub(lambda _: found, image) for image in IMAGE.findall(results[0])]
        return [{"type": "text", "text": "\n\n".join([summary, *images])}]


def _call(name: str, arguments: dict[str, str]) -> ToolUse:
    return {"type": "tool_use", "id": f"toolu_{uuid4().hex}", "name": name, "input": arguments}
