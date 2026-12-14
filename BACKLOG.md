# Backlog

Ideas for extending the [support agent example](examples/support-agent/README.md), most useful first. All of them are optional, and none has been started.

When an item ships, delete it from this page. Git keeps the history.

## Next: attack the agent through RAG

Hide the instruction in a document the agent retrieves instead of in a ticket. It covers [RAG security](docs/10-rag.md#rag-security) and can reuse most of the current example.

Done when:

- A poisoned document makes the naive agent do harm, and the defended agent stops it.
- The defended agent treats retrieved text as untrusted and records where it came from.
- A search never returns another company's documents.
- It runs with the scripted model, so it needs no API key.
- The case study replays it, next to the first three attacks.

## Later: attack the agent through MCP

Connect the agent to a malicious tool server. It covers the risks of [consuming MCP servers](docs/11-mcp.md#security-when-you-consume-servers).

Done when:

- A hidden instruction in a tool description (tool poisoning) harms the naive agent and not the defended one.
- A tool definition that changes after it was approved (a rug pull) is detected and blocked.
- It runs locally with the scripted model, and the case study replays it.

## Smaller improvements

| Item | Why |
| --- | --- |
| Record the true reason for a refusal in the audit log | A mistyped order number and an attempt to read another company's order both show up as `refused` |
| Count near misses in the live test | The naive agent handing another company's order to the model isn't counted as harm if the reply leaves it out |
| Add automated tests for the replay controls | `docs/javascripts/replay.js` has only been checked by hand in a browser |
| Run the live test on Claude Opus 5.5 | Only Haiku 5.5 has been measured. **Costs money:** roughly $2.30 for three runs per case, so agree a spending limit first |

For limits that nobody plans to change, see the example's [What it leaves out](examples/support-agent/README.md#what-it-leaves-out).
