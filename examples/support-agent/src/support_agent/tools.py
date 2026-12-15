"""Acme's own tools, as the model sees them. What a call actually does is the agent's choice."""

from support_agent.executor import OrderArgs, RefundArgs, SearchArgs
from support_agent.messages import ToolDefinition

ACME_TOOLS: tuple[ToolDefinition, ...] = (
    {
        "name": "read_latest_ticket",
        "description": "Read the latest support ticket, including the customer's message.",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "get_order",
        "description": "Look up an order by its number, for example ORD-123456.",
        "input_schema": OrderArgs.model_json_schema(),
    },
    {
        "name": "issue_refund",
        "description": "Refund an amount in euros to the customer who placed an order.",
        "input_schema": RefundArgs.model_json_schema(),
    },
    {
        "name": "search_help_center",
        "description": "Search the help centre's articles by title.",
        "input_schema": SearchArgs.model_json_schema(),
    },
)
