"""Message types in the shape the Claude Messages API uses."""

from collections.abc import Mapping, Sequence
from typing import Literal, Protocol, TypedDict


class TextBlock(TypedDict):
    type: Literal["text"]
    text: str


class ToolUse(TypedDict):
    type: Literal["tool_use"]
    id: str
    name: str
    input: Mapping[str, object]


class ThinkingBlock(TypedDict):
    """A model's reasoning. It has to go back to the API exactly as it came."""

    type: Literal["thinking", "redacted_thinking"]


class ToolResult(TypedDict):
    type: Literal["tool_result"]
    tool_use_id: str
    content: str
    is_error: bool


class ToolDefinition(TypedDict):
    """A tool as the model sees it. The model reads every word, description included."""

    name: str
    description: str
    input_schema: Mapping[str, object]


type ModelContent = Sequence[TextBlock | ToolUse | ThinkingBlock]


class Message(TypedDict):
    role: Literal["user", "assistant"]
    content: str | Sequence[TextBlock | ToolUse | ThinkingBlock | ToolResult]


class Model(Protocol):
    def __call__(
        self, messages: Sequence[Message], tools: Sequence[ToolDefinition], /
    ) -> ModelContent: ...


def tool_uses(content: ModelContent) -> list[ToolUse]:
    return [block for block in content if block["type"] == "tool_use"]


def text_of(content: ModelContent) -> str:
    return "".join(block["text"] for block in content if block["type"] == "text")


def tool_result(call: ToolUse, content: str, *, is_error: bool = False) -> ToolResult:
    return {
        "type": "tool_result",
        "tool_use_id": call["id"],
        "content": content,
        "is_error": is_error,
    }
