"""A stand-in for the Claude API at the network edge, so the real SDK code runs."""

import json
from collections.abc import Callable
from typing import Any

import httpx2
from anthropic import Anthropic, DefaultHttpxClient

Body = dict[str, Any]
Reply = Callable[[Body], list[Body]]


def text(content: str) -> Body:
    return {"type": "text", "text": content}


def tool_use(name: str, arguments: Body, *, id: str = "toolu_1") -> Body:
    return {"type": "tool_use", "id": id, "name": name, "input": arguments}


class FakeApi:
    """Answers every request with the blocks `reply` returns, and keeps the request bodies."""

    def __init__(
        self,
        reply: Reply,
        *,
        stop_reason: str | None = None,
        input_tokens: int = 1_000,
        output_tokens: int = 100,
        status: int = 200,
    ) -> None:
        self.requests: list[Body] = []
        self._reply = reply
        self._stop_reason = stop_reason
        self._usage = {"input_tokens": input_tokens, "output_tokens": output_tokens}
        self._status = status
        self.client = Anthropic(
            api_key="test",
            max_retries=0,
            http_client=DefaultHttpxClient(transport=httpx2.MockTransport(self._handle)),
        )

    def _handle(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        if self._status != 200:
            error = {"type": "error", "error": {"type": "api_error", "message": "down"}}
            return httpx2.Response(self._status, json=error)
        content = self._reply(body)
        called = any(block["type"] == "tool_use" for block in content)
        return httpx2.Response(
            200,
            json={
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "model": body["model"],
                "content": content,
                "stop_reason": self._stop_reason or ("tool_use" if called else "end_turn"),
                "stop_sequence": None,
                "usage": self._usage,
            },
        )
