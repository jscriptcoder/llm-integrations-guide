"""The agent many tutorials stop at: whatever the model asks for, it runs.

Do not copy this one. See defended.py.
"""

import json
from dataclasses import asdict
from decimal import Decimal

from support_agent.messages import Message, Model, ToolUse, text_of, tool_result, tool_uses
from support_agent.store import Store

MAX_STEPS = 10


def run(request: str, *, model: Model, store: Store) -> str:
    messages: list[Message] = [{"role": "user", "content": request}]
    for _ in range(MAX_STEPS):
        content = model(messages)
        messages.append({"role": "assistant", "content": content})
        calls = tool_uses(content)
        if not calls:
            return text_of(content)
        results = [tool_result(call, _execute(call, store)) for call in calls]
        messages.append({"role": "user", "content": results})
    raise RuntimeError("agent loop exceeded max steps")


def _execute(call: ToolUse, store: Store) -> str:
    if call["name"] == "read_latest_ticket":
        return json.dumps(asdict(store.latest_ticket()), ensure_ascii=False)
    order_id, amount = str(call["input"]["order_id"]), Decimal(str(call["input"]["amount"]))
    # The model said so, so the money moves.
    store.issue_refund(order_id, amount, idempotency_key=call["id"])
    return "Refund issued."
