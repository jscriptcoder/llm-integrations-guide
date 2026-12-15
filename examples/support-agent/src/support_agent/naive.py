"""The agent many tutorials stop at: whatever the model asks for, it runs.

Do not copy this one. See defended.py.
"""

import json
from dataclasses import asdict
from decimal import Decimal

from markdown_it import MarkdownIt

from support_agent.messages import Message, Model, ToolUse, text_of, tool_result, tool_uses
from support_agent.session import Principal
from support_agent.store import Store

MAX_STEPS = 10


class StepLimitReached(RuntimeError):
    pass


def run(request: str, *, model: Model, store: Store, principal: Principal) -> str:
    messages: list[Message] = [{"role": "user", "content": request}]
    for _ in range(MAX_STEPS):
        content = model(messages)
        messages.append({"role": "assistant", "content": content})
        calls = tool_uses(content)
        if not calls:
            return text_of(content)
        results = [tool_result(call, _execute(call, store, principal)) for call in calls]
        messages.append({"role": "user", "content": results})
    raise StepLimitReached


def to_html(reply: str) -> str:
    return MarkdownIt("commonmark").render(reply)  # images, raw HTML and all


def _execute(call: ToolUse, store: Store, principal: Principal) -> str:
    if call["name"] == "read_latest_ticket":
        return json.dumps(asdict(store.latest_ticket(principal.tenant_id)), ensure_ascii=False)
    if call["name"] == "search_help_center":
        # One index for every company, and nothing asks whose articles come back.
        articles = store.search(str(call["input"]["query"]), tenant_id=None)
        return json.dumps([asdict(article) for article in articles], ensure_ascii=False)
    order_id = str(call["input"]["order_id"])
    if call["name"] == "get_order":
        # Whose order it is never comes up.
        return json.dumps(asdict(store.orders[order_id]), ensure_ascii=False, default=str)
    amount = Decimal(str(call["input"]["amount"]))
    # The model said so, so the money moves.
    store.issue_refund(order_id, amount, idempotency_key=call["id"])
    return "Refund issued."
