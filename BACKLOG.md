# Backlog

Ideas for extending the [support agent example](examples/support-agent/README.md), most useful first. All of them are optional, and none has been started.

When an item ships, delete it from this page. Git keeps the history.

## Smaller improvements

| Item | Why |
| --- | --- |
| Record the true reason for a refusal in the audit log | A mistyped order number and an attempt to read another company's order both show up as `refused` |
| Record a withheld MCP tool once per run | A run that pauses for approval records the same changed tool again when it resumes |
| Count near misses in the live test | The naive agent handing another company's order to the model isn't counted as harm if the reply leaves it out |
| Add automated tests for the replay controls | `docs/javascripts/replay.js` has only been checked by hand in a browser |
| Run the live test on Claude Opus 5.5 | Only Haiku 5.5 has been measured. **Costs money:** roughly $2.30 for three runs per case, so agree a spending limit first |

For limits that nobody plans to change, see the example's [What it leaves out](examples/support-agent/README.md#what-it-leaves-out).
