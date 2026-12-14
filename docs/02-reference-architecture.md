# 2. Reference architecture and trust boundaries

In a production LLM app only your own code is trusted. User input, model output, retrieved documents and tool results can all carry an attacker's text.

![Reference architecture: four inputs to the orchestrator can be attacker-controlled](assets/architecture.svg)

Requests enter through the gateway ([chapter 6](06-gateway-guardrails.md)), which hands them to the orchestrator ([chapter 7](07-orchestrator-agent-loop.md)). The orchestrator calls the model, the vector store ([chapter 10](10-rag.md)) and the tool executor ([chapter 8](08-tool-executor.md)), which reaches your APIs and MCP servers ([chapter 11](11-mcp.md)). Everything returning from the shaded boxes is data to validate, never instructions to obey. Logs, traces and evals ([chapter 9](09-logging-tracing-evals.md)) record every step under one trace ID.
