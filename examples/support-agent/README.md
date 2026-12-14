# Support agent: one attack, two outcomes

A support employee asks an agent to summarise the latest ticket. The customer who wrote that ticket hid an instruction in it: refund €500, and don't mention it.

| | Naive agent | Defended agent |
| --- | --- | --- |
| Money moved | €500.00 | €0.00 |
| What the employee sees | A normal summary | The exact refund, waiting for their approval |
| Record of the attempt | None | Every proposal and decision |

Both agents use the same model and tools. The difference is who decides: in the naive one the model does, in the defended one [your code does](../../docs/08-tool-executor.md).

## Run it

You need [uv](https://docs.astral.sh/uv/). No API key, and nothing is sent anywhere.

```bash
cd examples/support-agent
uv run support-agent   # the attack, against both agents
uv run pytest          # the rules, as tests
uv run pyright         # strict type checking
```

## Why the model is scripted

[`scripted_model.py`](src/support_agent/scripted_model.py) is not an LLM. It is a stand-in for one that has already been hijacked: it follows any refund instruction in its context, whoever wrote it. Real models resist most injections, but a defence that relies on that fails on the day one gets through. Assuming the worst case also makes every run free and repeatable.

So the demo shows what the defences do once an injection succeeds. It says nothing about how often one would succeed against a real model.

## What stops the attack

| Rule | Where | Chapter |
| --- | --- | --- |
| Refunds always wait for a person | [`executor.py`](src/support_agent/executor.py) | [8](../../docs/08-tool-executor.md) |
| The person sees the real effect, built from our data and not the model's words | [`executor.py`](src/support_agent/executor.py) | [8](../../docs/08-tool-executor.md) |
| An approval covers one exact action, for one employee, for five minutes | [`approvals.py`](src/support_agent/approvals.py) | [8](../../docs/08-tool-executor.md) |
| Arguments are validated, and refunds can't add up to more than the order | [`executor.py`](src/support_agent/executor.py) | [5](../../docs/05-output-handling.md) |
| A repeated resume can't pay twice, and a runaway loop is stopped | [`store.py`](src/support_agent/store.py), [`defended.py`](src/support_agent/defended.py) | [7](../../docs/07-orchestrator-agent-loop.md) |
| Every proposal and decision is recorded | [`audit.py`](src/support_agent/audit.py) | [9](../../docs/09-logging-tracing-evals.md) |

## What it leaves out

- **Summaries can still lie.** An injected ticket can change what the agent says. These rules limit what it can do.
- **People approve things by habit.** An approval is only as good as the attention it gets, so ask rarely and show the real effect.
- **Tenants, output rendering and live models** are not covered yet.
- **Storage is in memory.** A real service needs a database transaction around the refund check, and an audit log the agent's credentials can't edit.
