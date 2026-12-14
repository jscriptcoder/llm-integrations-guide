# LLM integrations: a practical guide

*Last updated 14 December 2026.*

## How to read this guide

Every LLM integration is a small loop (prompt in, text or a tool request out) wrapped in ordinary engineering. Its security rests on one rule: **model output is untrusted input**, because anyone who gets text into the model's context can steer it.

The guide is written for full-stack engineers working in TypeScript on the front end and Python on the back end, with a focus on security. Code uses the Claude API, but every pattern applies to any provider. Fast-moving facts (MCP, OpenTelemetry conventions, OWASP lists) are current as of December 2026.

| Chapter | What it covers |
| --- | --- |
| [1. Foundations](01-foundations.md) | The mental model and the integration ladder |
| [2. Reference architecture](02-reference-architecture.md) | Where each component sits and which inputs are untrusted |
| [3. The core pattern: tool use](03-tool-use.md) | The tool loop in code, where integrations live, production basics |
| [4. Handling untrusted input](04-untrusted-input.md) | The input pipeline and designs that survive prompt injection |
| [5. Handling output safely](05-output-handling.md) | Sink-by-sink defenses, markdown exfiltration, validating tool calls |
| [6. Gateway and guardrails](06-gateway-guardrails.md) | Centralized controls, policy as config, securing the gateway |
| [7. The orchestrator and agent loop](07-orchestrator-agent-loop.md) | Workflows vs agents, a production loop, durability, context |
| [8. Least-privilege tool executor](08-tool-executor.md) | Capabilities, delegated identity, bound approvals, isolation |
| [9. Logging, tracing and evals](09-logging-tracing-evals.md) | Observability, audit trails and quality measurement |
| [10. RAG in depth](10-rag.md) | Chunking, embeddings, hybrid search, reranking, RAG security |
| [11. MCP in depth](11-mcp.md) | The 2026 stateless protocol and building a secure server |
| [12. Learning path](12-learning-path.md) | Four weeks of hands-on projects and the sources used |

Read [chapters 1 to 3](01-foundations.md) first. After that, each chapter stands on its own.

To see the defences at work, go to the [case study](case-study.md): three prompt-injection attacks replayed against two versions of the same agent.
