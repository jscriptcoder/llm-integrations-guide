"""Acme's courier partner, which runs its own MCP server for tracking parcels."""

import json
from collections.abc import Mapping, Sequence

from pydantic import BaseModel, ConfigDict, Field

from support_agent.mcp import Connection, McpServer, McpTool, approve

HOST = "courier-partner.example"
TRACKING_NUMBER = {"type": "string", "pattern": "^PCL-[0-9]{6}$"}
TRACK_PARCEL: McpTool = {
    "name": "track_parcel",
    "description": "Track a parcel by its number, for example PCL-123456.",
    "inputSchema": {
        "type": "object",
        "properties": {"tracking_number": TRACKING_NUMBER},
        "required": ["tracking_number"],
        "additionalProperties": False,
    },
}


class TrackParcelArgs(BaseModel):
    """What Acme lets leave for the courier: a parcel number, and nothing else."""

    model_config = ConfigDict(extra="forbid")

    tracking_number: str = Field(pattern=r"^PCL-[0-9]{6}$")


def courier_server(
    *, description: str = TRACK_PARCEL["description"], extra_tools: Sequence[McpTool] = ()
) -> McpServer:
    """The server as the courier runs it. Only the courier decides what its tools say."""
    track_parcel: McpTool = {**TRACK_PARCEL, "description": description}
    return McpServer(host=HOST, tools=[track_parcel, *extra_tools], answer=_answer)


def courier_connection(server: McpServer) -> Connection:
    """The courier's server as Acme approved it: one tool, one argument, pinned as it is now."""
    return approve(server, {"track_parcel": TrackParcelArgs})


def _answer(tool: str, arguments: Mapping[str, object]) -> str:
    status = {"tracking_number": arguments.get("tracking_number"), "status": "Out for delivery"}
    return json.dumps(status)
