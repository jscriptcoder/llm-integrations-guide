# 7. The orchestrator and agent loop

The orchestrator turns a stateless model into something that gets work done. It owns state, builds each call's context, runs the loop, dispatches tools, enforces limits and pauses for humans.

## Workflow or agent

If you can draw the flowchart, build a **workflow**: your code fixes the sequence and the LLM fills single steps. It is predictable, cheap, testable and easier to secure. Use an **agent** (the model chooses each next step) only when the steps can't be known in advance.

| Workflow pattern | How it works |
| --- | --- |
| Prompt chaining | Step A, a check, then step B |
| Routing | Classify, then send to a specialized prompt or model |
| Parallelization | Fan out subtasks, or run several attempts and vote |
| Orchestrator–workers | One LLM splits the task; workers do the pieces |
| Evaluator–optimizer | Generate, critique, revise |

## A production-grade agent loop

This Python orchestrator has typed tools, parallel tool calls, errors returned to the model, step and token budgets, taint tracking, a human-approval pause and serializable state.

```python
import asyncio, json, logging
from dataclasses import dataclass, field
from typing import Awaitable, Callable, Literal
import anthropic
from pydantic import BaseModel, ValidationError

client = anthropic.AsyncAnthropic()
log = logging.getLogger("agent")

Risk = Literal["read", "write", "external"]   # external = sends data out (email, HTTP, post)

@dataclass
class Tool:
    name: str
    description: str
    args: type[BaseModel]
    fn: Callable[[BaseModel, "RunContext"], Awaitable[dict]]
    risk: Risk = "read"
    returns_untrusted: bool = False            # web fetch, read email, RAG docs...

    def schema(self) -> dict:
        return {"name": self.name, "description": self.description,
                "input_schema": self.args.model_json_schema()}

@dataclass
class RunContext:                              # trusted and out of band: the model never sees or sets it
    user_id: str
    tenant_id: str

@dataclass
class RunState:                                # serializable: persist after every step
    messages: list[dict]
    status: Literal["running", "done", "awaiting_approval", "failed"] = "running"
    pending: list[dict] = field(default_factory=list)
    steps: int = 0
    tokens: int = 0
    tainted: bool = False

MAX_STEPS, TOKEN_BUDGET, MAX_RESULT_CHARS, TOOL_TIMEOUT = 15, 300_000, 20_000, 30

class Agent:
    def __init__(self, system: str, tools: list[Tool], model: str = "claude-sonnet-5-5"):
        self.system, self.model = system, model
        self.tools = {t.name: t for t in tools}

    def _needs_approval(self, tool: Tool, state: RunState) -> bool:
        return tool.risk == "external" or (tool.risk == "write" and state.tainted)

    async def run(self, state: RunState, ctx: RunContext, approved: frozenset[str] = frozenset()) -> RunState:
        if state.status == "awaiting_approval":            # resuming after a human decided
            state.messages.append({"role": "user",
                                   "content": await self._execute(state.pending, state, ctx, approved)})
            state.pending, state.status = [], "running"

        while state.steps < MAX_STEPS and state.tokens < TOKEN_BUDGET:
            state.steps += 1
            resp = await client.messages.create(
                model=self.model, max_tokens=4096,
                system=[{"type": "text", "text": self.system,
                         "cache_control": {"type": "ephemeral"}}],   # stable prefix for prompt caching
                tools=[t.schema() for t in self.tools.values()],
                messages=state.messages,
            )
            state.tokens += resp.usage.input_tokens + resp.usage.output_tokens
            state.messages.append({"role": "assistant",
                                   "content": [b.model_dump(exclude_none=True) for b in resp.content]})

            if resp.stop_reason != "tool_use":              # end_turn, max_tokens, refusal...
                state.status = "done" if resp.stop_reason == "end_turn" else "failed"
                return state

            calls = [{"id": b.id, "name": b.name, "input": b.input}
                     for b in resp.content if b.type == "tool_use"]
            if any(c["name"] in self.tools and self._needs_approval(self.tools[c["name"]], state)
                   for c in calls):
                state.pending, state.status = calls, "awaiting_approval"
                return state                                # caller persists state and asks the human

            state.messages.append({"role": "user",
                                   "content": await self._execute(calls, state, ctx, frozenset())})

        state.status = "failed"                             # budget exhausted
        return state

    async def _execute(self, calls, state, ctx, approved) -> list[dict]:
        # all results for one assistant turn go back in ONE user message, order preserved
        return list(await asyncio.gather(*(self._one(c, state, ctx, approved) for c in calls)))

    async def _one(self, call: dict, state: RunState, ctx: RunContext, approved) -> dict:
        def result(content: str, error: bool = False) -> dict:
            return {"type": "tool_result", "tool_use_id": call["id"],
                    "content": content, "is_error": error}

        tool = self.tools.get(call["name"])
        if tool is None:
            return result(f"Unknown tool '{call['name']}'.", True)
        if self._needs_approval(tool, state) and call["id"] not in approved:
            return result("The user declined this action.", True)
        try:
            args = tool.args.model_validate(call["input"])
        except ValidationError as e:
            return result(f"Invalid arguments: {e.errors(include_url=False)}", True)  # lets the model self-correct
        try:
            out = await asyncio.wait_for(tool.fn(args, ctx), timeout=TOOL_TIMEOUT)
        except asyncio.TimeoutError:
            return result("Tool timed out. Try a narrower request.", True)
        except Exception:
            log.exception("tool %s failed", tool.name)    # details go to logs, not to the model
            return result("Tool failed with an internal error.", True)

        if tool.returns_untrusted:
            state.tainted = True
        text = json.dumps(out, default=str)
        if len(text) > MAX_RESULT_CHARS:
            text = text[:MAX_RESULT_CHARS] + "\n[truncated: use the tool's pagination or filter arguments]"
        return result(text)
```

- **`RunContext` carries identity out of band.** Tools read the user from your session, so a hijacked model can't impersonate anyone.
- **Approval is a pause, not a blocking wait.** `run()` returns `awaiting_approval`; you persist state, show the exact pending call, and later resume with the approved IDs.
- **Taint tracking:** once a web page or email is read, write actions need a human. This breaks the "lethal trifecta" of private data, untrusted content and an exfiltration channel.

## Production design decisions

- **Several stop conditions:** model finished, step cap, token or money budget, wall-clock timeout, and a no-progress check (same tool and arguments three times). Treat `max_tokens` as a failure, not a finish.
- **Errors are model input.** Return actionable `is_error` results ("date must be YYYY-MM-DD"). Never return stack traces.
- **Durability:** persist state after every step, and use `tool_use_id` as the idempotency key for write tools so a crash-and-resume can't refund twice. For long runs, consider durable execution (Temporal, LangGraph checkpoints).
- **Context management:** truncate and paginate tool results, clear stale results, compact history past a threshold, keep notes in a scratchpad, and delegate subtasks to subagents with clean contexts that return summaries.
- **Concurrency:** one lock per conversation, so a double-click can't run two loops on the same state.
- **Streaming UX:** emit typed SSE events (`text_delta`, `tool_started`, `tool_finished`, `approval_required`, `done`, `error`). Visible progress makes slow agents tolerable.

## Tool design

Agent quality depends more on tools than on prompts.

- Few, well-scoped tools: `search_orders(customer_email, status?, limit)` instead of a raw `GET /orders`.
- Descriptions written like docs for a new colleague: when to use it, when not to, argument formats, an example.
- Concise output: names over opaque IDs, a relevant subset over 500 rows, with filter and pagination arguments.
- Hard to misuse: enums instead of free strings, absolute values, `dry_run` for destructive operations.

## Testing agents

- **Trajectory evals:** assert on the path, not only the answer: right tools, no forbidden tools, within N steps.
- **Mocked tools** for deterministic tests; record-and-replay of real runs for regression.
- **Adversarial cases:** injected instructions in tool results must not trigger unapproved writes or external calls.
- **In production:** success rate, steps per task, cost per task, approval and decline rates.

## Frameworks

Build the raw loop once to understand it, then use a framework for streaming, checkpointing, subagents and tracing: the Claude Agent SDK (the harness behind Claude Code), LangGraph, Pydantic AI, the Vercel AI SDK, or the OpenAI Agents SDK. Check current docs before choosing.
