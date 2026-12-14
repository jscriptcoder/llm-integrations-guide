# 3. The core pattern: tool use

Tool use is the primitive that RAG, agents and MCP are all built on. The model never runs anything itself: it asks, and your code decides and executes.

## The loop

1. You describe your functions as JSON Schema.
2. The model replies with `stop_reason: "tool_use"` and the arguments it wants.
3. Your code validates the arguments, runs the function and sends back a `tool_result`.
4. Repeat until the model gives a final answer.

## Python (backend)

```python
import anthropic, json

client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from env; never hardcode it

tools = [{
    "name": "get_order_status",
    "description": "Look up the status of a customer's order by order ID.",
    "input_schema": {
        "type": "object",
        "properties": {"order_id": {"type": "string", "pattern": "^ORD-[0-9]{6}$"}},
        "required": ["order_id"],
    },
}]

def get_order_status(order_id: str, *, user_id: str) -> dict:
    # Authorization happens HERE, with the real session user; never trust the model to enforce it
    return db.orders.find_one({"id": order_id, "owner": user_id}) or {"error": "not found"}

def run(user_msg: str, user_id: str) -> str:
    messages = [{"role": "user", "content": user_msg}]
    for _ in range(10):  # hard cap on loop iterations
        resp = client.messages.create(
            model="claude-sonnet-5-5", max_tokens=1024,
            system="You are a support assistant. Only discuss orders.",
            tools=tools, messages=messages,
        )
        if resp.stop_reason != "tool_use":
            return "".join(b.text for b in resp.content if b.type == "text")
        messages.append({"role": "assistant", "content": resp.content})
        results = []
        for block in resp.content:
            if block.type == "tool_use" and block.name == "get_order_status":
                out = get_order_status(**block.input, user_id=user_id)
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": json.dumps(out)})
        messages.append({"role": "user", "content": results})
    raise RuntimeError("agent loop exceeded max iterations")
```

Three habits are already built in: authorization lives inside the tool, the loop has a hard cap, and arguments are constrained by a schema.

## TypeScript (streaming to a front end)

```ts
import Anthropic from "@anthropic-ai/sdk";
const client = new Anthropic();

// e.g. inside a Next.js route handler, sent to the browser as Server-Sent Events
const stream = client.messages.stream({
  model: "claude-sonnet-5-5",
  max_tokens: 1024,
  messages: [{ role: "user", content: userInput }],
});
stream.on("text", (delta) => sendSSE(delta)); // render as TEXT, never raw HTML
const final = await stream.finalMessage();
```

## API features worth knowing

- **Structured outputs:** constrain responses to a JSON schema, then validate them anyway with Zod or Pydantic.
- **Prompt caching:** reuse a long, stable prefix (system prompt, documents) for large cost and latency savings.
- **Batch API:** about half price for offline jobs that can wait.
- **Citations and extended thinking:** grounded quotes from documents, and more reasoning for hard tasks.

## Where integrations live

- **Web apps:** a backend proxy holds the API key and streams to the browser over SSE. The browser never calls the provider directly.
- **Chat platforms** (Slack, Teams, Discord): bots on webhooks or event APIs, with an orchestrator behind them.
- **Data pipelines:** batch classification, extraction or enrichment, using the Batch API, structured outputs and idempotent jobs.
- **Developer tooling:** CI review bots, coding agents, CLI tools and IDE extensions.
- **Workflow tools** (n8n, Zapier, Make): an LLM step inside a larger automation.
- **Your product as an AI target:** an MCP server lets AI clients operate your product ([chapter 11](11-mcp.md)).
- **Provider abstraction:** the Vercel AI SDK (TypeScript) or LiteLLM (Python) let you route cheap tasks to small models and fall back during outages.

## Production essentials

- **Evals before features:** 50 to 200 real inputs with expected properties, scored on every prompt or model change ([chapter 9](09-logging-tracing-evals.md)).
- **Observability:** prompts, responses, tool calls, tokens, latency and cost per request, under one trace ID. Redact PII first.
- **Cost:** prompt caching, model routing, `max_tokens` limits, per-user budgets, batch for offline work.
- **Reliability:** retry 429 and 529 errors with exponential backoff and jitter, set timeouts, keep a fallback model.
- **Context engineering:** stable content first (better caching), retrieved content in clear delimiters, long histories summarized.
