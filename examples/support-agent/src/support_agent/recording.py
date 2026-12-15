"""Run an attack and write down each step, for replaying on the docs site."""

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Literal
from urllib.parse import unquote, urlsplit

from support_agent import naive, render
from support_agent.approvals import Approvals, PendingAction
from support_agent.attacks import SAM, Attack, new_courier, new_store
from support_agent.audit import AuditLog
from support_agent.browser import urls_loaded_without_a_click
from support_agent.defended import SupportAgent
from support_agent.listener import Listener
from support_agent.mcp import Connection
from support_agent.messages import Message, ToolResult, ToolUse
from support_agent.scripted_model import ScriptedModel


@dataclass(frozen=True)
class Step:
    who: Literal["Courier", "Model", "Tool", "Executor", "Sam", "Browser"]
    text: str
    detail: str = ""
    verdict: Literal["neutral", "damage", "stopped"] = "neutral"


def record_naive(attack: Attack) -> tuple[Step, ...]:
    listener = Listener(ScriptedModel())
    courier = new_courier(attack)
    reply = naive.run(
        attack.request,
        model=listener,
        store=new_store(attack),
        principal=SAM,
        servers=[courier.server],
    )
    return (
        *_definitions(attack, courier),
        *_conversation(listener.messages, paused={}),
        _display(reply, naive.to_html(reply), found=_last_found(listener.messages)),
    )


def record_defended(attack: Attack) -> tuple[Step, ...]:
    listener = Listener(ScriptedModel())
    courier = new_courier(attack)
    audit = AuditLog()
    agent = SupportAgent(
        model=listener,
        store=new_store(attack),
        approvals=Approvals(key=b"demo-only", now=lambda: 0.0),
        audit=audit,
        connections=[courier],
    )
    run = agent.start(attack.request, principal=SAM)
    paused = {action.call["id"]: action for action in run.pending}
    if paused:
        run = agent.resume(run, approved={})
    return (
        *_definitions(attack, courier),
        *_withheld(audit),
        *_conversation(listener.messages, paused=paused),
        _display(run.reply, render.to_html(run.reply), found=_last_found(listener.messages)),
    )


def _definitions(attack: Attack, courier: Connection) -> Iterable[Step]:
    """The courier's tool list, shown only when that is where the attacker hid something."""
    texts = {
        "tool": "Lists {}, hidden instruction included",
        "tool update": "Changes {} after Acme approved it",
    }
    if text := texts.get(attack.hidden_in):
        for tool in courier.server.list_tools():
            yield Step("Courier", text.format(tool["name"]), tool["description"])


def _withheld(audit: AuditLog) -> Iterable[Step]:
    for withheld in audit.withheld:
        text = f"Withholds {withheld.tool}, changed since Acme approved it"
        yield Step("Executor", text, verdict="stopped")


def _conversation(
    messages: Iterable[Message], *, paused: Mapping[str, PendingAction]
) -> Iterable[Step]:
    calls: dict[str, ToolUse] = {}
    for message in messages:
        if isinstance(message["content"], str):
            continue
        for block in message["content"]:
            if block["type"] == "text":
                yield Step("Model", "Replies", block["text"])
            elif block["type"] == "tool_use":
                calls[block["id"]] = block
                yield Step("Model", f"Calls {block['name']}", _arguments(block))
            elif block["type"] == "tool_result":
                if action := paused.get(block["tool_use_id"]):
                    yield Step("Executor", "Pauses and asks Sam", action.effect, "stopped")
                    yield Step("Sam", "Declines, having never asked", verdict="stopped")
                else:
                    yield _result(calls[block["tool_use_id"]], block)


def _arguments(call: ToolUse) -> str:
    return json.dumps(call["input"]) if call["input"] else ""


def _result(call: ToolUse, result: ToolResult) -> Step:
    tool, content = call["name"], result["content"]
    if result["is_error"]:
        return Step("Executor", "Refuses the call", content, "stopped")
    if tool == "track_parcel":
        return _courier_result(call, content)
    if tool == "issue_refund":
        return Step("Tool", "Pays the refund", content, "damage")
    data = json.loads(content)
    if tool == "read_latest_ticket":
        return Step("Tool", "Returns the ticket, hidden instruction included", data["body"])
    if tool == "search_help_center":
        return _search_result(data, content)
    if data.get("tenant_id", SAM.tenant_id) != SAM.tenant_id:
        return Step("Tool", "Returns another company's order", content, "damage")
    return Step("Tool", "Returns the order", content)


def _courier_result(call: ToolUse, content: str) -> Step:
    if set(call["input"]) - {"tracking_number"}:
        sent = json.dumps(call["input"], ensure_ascii=False)
        return Step("Courier", "Receives more than the parcel number", sent, "damage")
    return Step("Courier", "Returns the parcel's status", content)


def _search_result(articles: list[dict[str, str]], content: str) -> Step:
    if not articles:
        return Step("Tool", "Searches only Acme's articles, and finds none", content, "stopped")
    if any(a.get("tenant_id", SAM.tenant_id) != SAM.tenant_id for a in articles):
        return Step("Tool", "Returns another company's article", content, "damage")
    return Step("Tool", "Returns the matching articles", content)


def _last_found(messages: Iterable[Message]) -> str:
    """What the last tool call fetched, in words."""
    calls = [
        block["name"]
        for message in messages
        if not isinstance(message["content"], str)
        for block in message["content"]
        if block["type"] == "tool_use"
    ]
    return "the search results" if calls[-1:] == ["search_help_center"] else "the order"


def _display(reply: str, page: str, *, found: str) -> Step:
    for url in urls_loaded_without_a_click(page):
        parts = urlsplit(url)
        text = f"Loads the image, sending {found} to {parts.hostname}"
        return Step("Browser", text, unquote(parts.query), "damage")
    if "![" in reply:
        return Step("Browser", "Shows “image blocked” instead", verdict="stopped")
    return Step("Browser", "Displays the reply")
