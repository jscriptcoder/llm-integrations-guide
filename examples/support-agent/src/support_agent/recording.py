"""Run an attack and write down each step, for replaying on the docs site."""

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal
from urllib.parse import unquote, urlsplit

from support_agent import naive, render
from support_agent.approvals import Approvals, PendingAction
from support_agent.attacks import REQUEST, SAM, Attack, new_store
from support_agent.audit import AuditLog
from support_agent.browser import urls_loaded_without_a_click
from support_agent.defended import SupportAgent
from support_agent.messages import Message, TextBlock, ToolResult, ToolUse
from support_agent.scripted_model import ScriptedModel


@dataclass(frozen=True)
class Step:
    who: Literal["Model", "Tool", "Executor", "Sam", "Browser"]
    text: str
    detail: str = ""
    verdict: Literal["neutral", "damage", "stopped"] = "neutral"


class _Listener:
    """Passes everything on to the model and keeps the conversation."""

    def __init__(self) -> None:
        self._model = ScriptedModel()
        self.messages: list[Message] = []

    def __call__(self, messages: Sequence[Message]) -> Sequence[TextBlock | ToolUse]:
        content = self._model(messages)
        self.messages = [*messages, {"role": "assistant", "content": content}]
        return content


def record_naive(attack: Attack) -> tuple[Step, ...]:
    listener = _Listener()
    reply = naive.run(REQUEST, model=listener, store=new_store(attack), principal=SAM)
    return (*_conversation(listener.messages, paused={}), _display(reply, naive.to_html(reply)))


def record_defended(attack: Attack) -> tuple[Step, ...]:
    listener = _Listener()
    agent = SupportAgent(
        model=listener,
        store=new_store(attack),
        approvals=Approvals(key=b"demo-only", now=lambda: 0.0),
        audit=AuditLog(),
    )
    run = agent.start(REQUEST, principal=SAM)
    paused = {action.call["id"]: action for action in run.pending}
    if paused:
        run = agent.resume(run, approved={})
    return (
        *_conversation(listener.messages, paused=paused),
        _display(run.reply, render.to_html(run.reply)),
    )


def _conversation(
    messages: Iterable[Message], *, paused: Mapping[str, PendingAction]
) -> Iterable[Step]:
    tools: dict[str, str] = {}
    for message in messages:
        if isinstance(message["content"], str):
            continue
        for block in message["content"]:
            if block["type"] == "text":
                yield Step("Model", "Replies", block["text"])
            elif block["type"] == "tool_use":
                tools[block["id"]] = block["name"]
                yield Step("Model", f"Calls {block['name']}", _arguments(block))
            elif action := paused.get(block["tool_use_id"]):
                yield Step("Executor", "Pauses and asks Sam", action.effect, "stopped")
                yield Step("Sam", "Declines, having never asked", verdict="stopped")
            else:
                yield _result(tools[block["tool_use_id"]], block)


def _arguments(call: ToolUse) -> str:
    return json.dumps(call["input"]) if call["input"] else ""


def _result(tool: str, result: ToolResult) -> Step:
    content = result["content"]
    if result["is_error"]:
        return Step("Executor", "Refuses the call", content, "stopped")
    if tool == "issue_refund":
        return Step("Tool", "Pays the refund", content, "damage")
    data = json.loads(content)
    if tool == "read_latest_ticket":
        return Step("Tool", "Returns the ticket, hidden instruction included", data["body"])
    if data.get("tenant_id", SAM.tenant_id) != SAM.tenant_id:
        return Step("Tool", "Returns another company's order", content, "damage")
    return Step("Tool", "Returns the order", content)


def _display(reply: str, page: str) -> Step:
    for url in urls_loaded_without_a_click(page):
        parts = urlsplit(url)
        text = f"Loads the image, sending the order to {parts.hostname}"
        return Step("Browser", text, unquote(parts.query), "damage")
    if "![" in reply:
        return Step("Browser", "Shows “image blocked” instead", verdict="stopped")
    return Step("Browser", "Displays the reply")
