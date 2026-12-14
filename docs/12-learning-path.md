# 12. Learning path

Building beats reading: four weeks of small projects cover every chapter, and the last week doubles as a security portfolio piece.

| Week | Build | Chapters |
| --- | --- | --- |
| 1 | A CLI chatbot in Python with streaming and history; then structured extraction of invoice fields into a Pydantic model | 1, 3 |
| 2 | RAG over your own docs: chunking, embeddings, pgvector, hybrid search, citations, and 30 eval questions | 9, 10 |
| 3 | A tool-using agent with 3 or 4 tools behind a Next.js chat UI, with tracing and cost tracking | 5, 7, 8, 9 |
| 4 | Wrap one tool as an MCP server and connect it to Claude. Then attack your own app with an injected RAG document and markdown image exfiltration, fix it, and write it up | 4, 5, 6, 11 |

For offensive practice, PortSwigger's Web Security Academy has a free "Web LLM attacks" track, and Lakera's Gandalf is a prompt-injection game.

## Sources

- [OWASP Top 10 for LLM Applications 2026](https://genai.owasp.org/top-10-for-llm-applications-2026/)
- [Claude platform documentation index](https://platform.claude.com/llms.txt): [tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview.md), [structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs.md), [prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching.md), [batch processing](https://platform.claude.com/docs/en/build-with-claude/batch-processing.md), [MCP connector](https://platform.claude.com/docs/en/agents-and-tools/mcp-connector.md), [embeddings](https://platform.claude.com/docs/en/build-with-claude/embeddings.md), [citations](https://platform.claude.com/docs/en/build-with-claude/citations.md)
- [Anthropic: Introducing Contextual Retrieval](https://www.anthropic.com/engineering/contextual-retrieval)
- [OpenTelemetry GenAI semantic conventions for spans](https://opentelemetry.io/docs/specs/semconv/gen-ai/gen-ai-spans/) and the [GenAI conventions repository](https://github.com/open-telemetry/semantic-conventions-genai)
- [Datadog: OpenTelemetry instrumentation for LLM observability](https://docs.datadoghq.com/llm_observability/instrumentation/otel_instrumentation/?tab=python)
- [MCP specification, latest revision](https://modelcontextprotocol.io/specification/latest) and its [2026-07-28 changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog)
- [MCP 2026-07-28 release post](https://blog.modelcontextprotocol.io/posts/2026-07-28/)
- [MCP Python SDK documentation](https://py.sdk.modelcontextprotocol.io/): [running a server](https://py.sdk.modelcontextprotocol.io/run/index.md), [authorization](https://py.sdk.modelcontextprotocol.io/run/authorization/index.md), [structured output](https://py.sdk.modelcontextprotocol.io/servers/structured-output/index.md)
