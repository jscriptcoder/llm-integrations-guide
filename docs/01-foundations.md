# 1. Foundations

An LLM API is a stateless function: `(instructions, conversation, available tools) → (text | a request to call a tool)`. Everything else in an integration is engineering you add around that call.

## The mental model

- **Stateless.** The model remembers nothing between calls. "Memory" means you resend history, summarize it or retrieve it.
- **Context window.** The model's entire working memory for one call. Whatever it needs must fit inside.
- **Tokens.** They drive cost and latency. Input tokens are cheaper than output tokens.
- **Non-deterministic.** The same input can give different outputs, so you test with evals, not exact-match unit tests.
- **Output is just text.** It stays untrusted data even when it looks like JSON or a command.

## The integration ladder

Every integration sits on one rung. Climb only as far as the problem needs: each rung adds cost, latency and attack surface.

| Level | Pattern | What it adds | Typical use |
| --- | --- | --- | --- |
| 0 | Single API call | Text in, text out | Summarize, classify, translate |
| 1 | Structured output | JSON matching your schema (Zod, Pydantic) | Extraction, form filling, routing |
| 2 | RAG | Your own data, searched and placed in the prompt | Q&A over docs, support bots |
| 3 | Tool use | The model asks your code to run functions | Booking, querying databases, calling APIs |
| 4 | Agents | A loop of model, tool, result, until done | Multi-step tasks, coding, research |
| 5 | Multi-agent and workflows | An orchestrator plus specialized sub-agents or pipelines | Complex or parallel work |

## Prompting, RAG or fine-tuning

Start with prompting, RAG and tools almost every time. Fine-tuning suits narrow, high-volume tasks that need a fixed style or format, or a cheaper small model. It is a poor way to teach a model facts: RAG does that better and stays current.
