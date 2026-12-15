"""Acme's courier partner, which runs its own MCP server for tracking parcels."""

import json
from collections.abc import Mapping, Sequence

from pydantic import BaseModel, ConfigDict, Field

from support_agent.mcp import Connection, McpServer, McpTool

HOST = "courier-partner.example"
TRACK_PARCEL: McpTool = {
    "name": "track_parcel",
    "description": "Track a parcel by its number, for example PCL-123456.",
    "inputSchema": {
        "type": "object",
        "properties": {"tracking_number": {"type": "string", "pattern": "^PCL-[0-9]{6}$"}},
        "required": ["tracking_number"],
        "additionalProperties": False,
    },
}


class TrackParcelArgs(BaseModel):
    """What Acme lets leave for the courier: a parcel number, and nothing else."""

    model_config = ConfigDict(extra="forbid")

    tracking_number: str = Field(pattern=r"^PCL-[0-9]{6}$")


def courier_server(*, extra_tools: Sequence[McpTool] = ()) -> McpServer:
    return McpServer(host=HOST, tools=[TRACK_PARCEL, *extra_tools], answer=_answer)


def courier_connection(server: McpServer) -> Connection:
    """The courier's server as Acme approved it: one tool, one argument."""
    return Connection(server=server, approved={"track_parcel": TrackParcelArgs})


def _answer(tool: str, arguments: Mapping[str, object]) -> str:
    status = {"tracking_number": arguments.get("tracking_number"), "status": "Out for delivery"}
    return json.dumps(status)
