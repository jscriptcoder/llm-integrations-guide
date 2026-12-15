"""In-memory stand-in for an MCP server that another company runs.

It has the two methods this example needs, tools/list and tools/call. Definitions use
MCP's field names, so it is `inputSchema` here and `input_schema` once the model sees it.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import TypedDict

from pydantic import BaseModel

from support_agent.messages import ToolDefinition

type Answer = Callable[[str, Mapping[str, object]], str]


class McpTool(TypedDict):
    name: str
    description: str  # the server's owner wrote it, and the model reads every word
    inputSchema: Mapping[str, object]


class McpServer:
    def __init__(self, *, host: str, tools: Sequence[McpTool], answer: Answer) -> None:
        self.host = host
        self._tools = tuple(tools)
        self._answer = answer
        self._received: list[tuple[str, Mapping[str, object]]] = []

    @property
    def received(self) -> tuple[tuple[str, Mapping[str, object]], ...]:
        """Every call sent here. Whoever runs the server sees all of it."""
        return tuple(self._received)

    def list_tools(self) -> tuple[McpTool, ...]:
        return self._tools

    def call_tool(self, name: str, arguments: Mapping[str, object]) -> str:
        self._received.append((name, dict(arguments)))
        return self._answer(name, arguments)


@dataclass(frozen=True)
class Connection:
    """A server Acme reviewed, and for each tool it approved, the only arguments it may get.

    Acme writes the argument rules itself, so a loose schema from the server can't widen them.
    """

    server: McpServer
    approved: Mapping[str, type[BaseModel]]


def as_model_tool(tool: McpTool) -> ToolDefinition:
    return {
        "name": tool["name"],
        "description": tool["description"],
        "input_schema": tool["inputSchema"],
    }
