# 8. The least-privilege tool executor

The model is an untrusted client proposing actions; the executor is the security boundary that decides and performs them. Design it like a public API that an attacker can call with arbitrary arguments, because with prompt injection that is the threat model.

## Principles

1. **Capabilities, not access.** No `run_sql`, `http_request`, `shell` or `read_file(path)`. Expose narrow verbs: `get_order(order_id)`, `draft_reply(ticket_id, body)`.
2. **Bind, don't ask.** Anything the model needn't choose is not an argument. Tenant, user, account and recipient come from trusted context.
3. **Delegated authority.** Effective permission is the intersection of what the user, the agent and this task may do. Mint short-lived, one-scope credentials per call (OAuth 2.0 Token Exchange, RFC 8693). The model never sees a credential.
4. **Per-task tool grants.** A summarize task gets read tools only. A tool that isn't loaded can't be called by an injection.
5. **Default deny with a central policy decision point** over principal, action, resource and context, written as tested code (OPA/Rego, AWS Cedar, or plain Python).
6. **Blast-radius caps:** at most 3 emails per run, at most €200 of refunds per user per day, at most 50 rows per query.
7. **Approvals bound to exact arguments.** Show the resolved effect, sign over a hash of the canonical arguments, and expire the approval. Otherwise what was approved and what runs can differ.
8. **Reversible first:** draft over send, soft delete over delete, `dry_run` options. The irreversible step is its own tool that always needs approval.
9. **Isolation:** code in a sandbox (gVisor or Firecracker, read-only filesystem, no network); network tools through an allowlisted egress proxy; each MCP server in its own container with its own credentials.
10. **Minimized, labeled results:** only the fields the task needs, sensitive ones redacted, external content marked untrusted.
11. **Immutable audit** of every decision: principal, tool, argument hash, policy version, decision, approver, `tool_use_id`.
12. **Kill switches:** per-tool and per-agent flags you can flip in seconds, and alerts on spikes in denials.

## The execution pipeline

Every call passes these stages in order; any stage can stop it.

1. Resolve the tool from the per-task allowlist.
2. Validate arguments: schema, then semantic bounds.
3. Load the resource server-side and run the policy decision.
4. Check limits and quotas.
5. Verify an approval bound to these exact arguments, if required.
6. Mint a scoped credential.
7. Execute in the right runtime, with a timeout.
8. Filter the result.
9. Audit.

## Executor code

```python
import hashlib, hmac, json, time
from dataclasses import dataclass
from typing import Awaitable, Callable, Literal
from pydantic import BaseModel

Decision = Literal["allow", "deny", "approve"]

@dataclass(frozen=True)
class ToolSpec:
    name: str
    action: str                       # e.g. "orders:refund": maps to credential scope and policy
    args: type[BaseModel]
    load_resource: Callable[[BaseModel, "Principal"], Awaitable[dict | None]]
    run: Callable[[BaseModel, dict, str], Awaitable[dict]]   # (args, resource, scoped_token)
    result_fields: tuple[str, ...]    # allowlist of fields returned to the model
    reversible: bool = True
    read_only: bool = False           # changes nothing and sends nothing out
    returns_untrusted: bool = False   # tickets, emails, web pages, RAG chunks...
    max_per_run: int = 10

@dataclass(frozen=True)
class Principal:                      # from your session: trusted
    user_id: str
    tenant_id: str
    roles: frozenset[str]

@dataclass
class TaskGrant:                      # decided by YOUR code per task, before the model runs
    tools: frozenset[str]
    tainted: bool = False             # set by the executor; save it with the run's state
    counts: dict[str, int] | None = None

APPROVAL_KEY = b"load-from-secrets-manager"

def canonical(args: BaseModel) -> str:
    return json.dumps(args.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))

def approval_token(tool_use_id: str, tool: str, args: BaseModel, user_id: str, exp: int | str) -> str:
    msg = f"{tool_use_id}|{tool}|{canonical(args)}|{user_id}|{exp}".encode()
    return f"{exp}.{hmac.new(APPROVAL_KEY, msg, hashlib.sha256).hexdigest()}"

def verify_approval(token: str | None, tool_use_id, tool, args, user_id) -> bool:
    if not token or not token.isascii():                 # compare_digest rejects non-ASCII text
        return False
    exp, _, _ = token.partition(".")
    if not hmac.compare_digest(token, approval_token(tool_use_id, tool, args, user_id, exp)):
        return False
    return time.time() <= int(exp)                       # safe to parse: we signed it

def policy(p: Principal, spec: ToolSpec, resource: dict, args: BaseModel, grant: TaskGrant) -> Decision:
    if resource.get("tenant_id") != p.tenant_id:
        return "deny"                                    # cross-tenant: never
    if spec.action == "orders:refund":
        if resource["owner_id"] != p.user_id and "support_agent" not in p.roles:
            return "deny"
        if args.amount > resource["refundable"]:         # total minus earlier refunds
            return "deny"
        return "approve"                                 # money moves, so always a human
    if not spec.reversible or (grant.tainted and not spec.read_only):
        return "approve"
    return "allow"

class Executor:
    def __init__(self, registry: dict[str, ToolSpec], broker, audit):
        self.registry, self.broker, self.audit = registry, broker, audit

    async def execute(self, call: dict, p: Principal, grant: TaskGrant,
                      approval: str | None = None) -> dict:
        def out(status: str, content: str, error: bool = True) -> dict:
            self.audit.write(user=p.user_id, tenant=p.tenant_id, tool=call["name"],
                             tool_use_id=call["id"], status=status,
                             args_sha=hashlib.sha256(json.dumps(call["input"], sort_keys=True).encode()).hexdigest())
            return {"type": "tool_result", "tool_use_id": call["id"], "content": content, "is_error": error}

        spec = self.registry.get(call["name"])
        if spec is None or spec.name not in grant.tools:                       # 1. resolve
            return out("denied_not_granted", "This tool is not available for this task.")
        try:
            args = spec.args.model_validate(call["input"])                      # 2. validate
        except Exception as e:
            return out("invalid_args", f"Invalid arguments: {e}")
        resource = await spec.load_resource(args, p)                            # 3. load + policy
        if resource is None:
            return out("not_found", "Not found.")                               # same message as forbidden
        decision = policy(p, spec, resource, args, grant)
        if decision == "deny":
            return out("denied_policy", "Not found.")
        counts = grant.counts if grant.counts is not None else {}               # 4. limits
        if counts.get(spec.name, 0) >= spec.max_per_run:
            return out("rate_limited", f"Limit reached for {spec.name} in this task.")
        if decision == "approve" and not verify_approval(                       # 5. bound approval
                approval, call["id"], spec.name, args, p.user_id):
            return out("approval_required", "APPROVAL_REQUIRED")                # the orchestrator pauses on this
        token = await self.broker.token_for(p, scope=spec.action, ttl_s=60)     # 6. scoped credential
        try:
            raw = await spec.run(args, resource, token)                         # 7. execute (sandboxed)
        except Exception:
            return out("tool_error", "The action failed due to an internal error.")
        counts[spec.name] = counts.get(spec.name, 0) + 1
        grant.counts = counts
        if spec.returns_untrusted:
            grant.tainted = True                                                # later writes need a human
        filtered = {k: raw[k] for k in spec.result_fields if k in raw}          # 8. minimize
        return out("ok", json.dumps(filtered, default=str), error=False)        # 9. audit (inside out())
```

- "Not found" and "forbidden" return the same message, so IDs in other tenants can't be enumerated.
- The resource is loaded server-side; the model's claims about it are never trusted.
- **Check refunds against what is left, not the order total.** Otherwise two approved €50 refunds on an €80 order both pass. Parallel calls can still load the same balance, so `run` must repeat the check inside the database transaction that issues the refund.
- **Taint lasts for the whole run.** Once a tool returns untrusted content, later writes need approval, while read-only tools keep working. If you use this executor with the loop in [chapter 7](07-orchestrator-agent-loop.md), keep one taint flag, not one in each.
- The approval signature covers `tool_use_id`, canonical arguments, user and expiry. Change one character and it fails.
- The broker's token lasts 60 seconds with one scope, so even buggy tool code can't do more.

## MCP servers as executors

- **Isolate each server** in its own container with minimal credentials and an egress allowlist. A local stdio server otherwise runs with the user's full OS permissions.
- **No token passthrough.** A remote server should receive a token issued for it, never the user's upstream token to forward. Forwarding creates a confused deputy.
- **Pin and hash tool descriptions.** They enter the model's context directly, so a changed description is an injection channel.
- **Wrap MCP tools in your executor,** so "the server allows it" is never the only check.

## Tests to automate

- Cross-tenant IDs on every tool: deny, with the same message as not found.
- A tool outside the task grant: deny.
- Change one argument after approval, and replay an expired approval: both deny.
- Send a malformed approval token: deny, not crash.
- Exceed `max_per_run`: deny.
- After an untrusted read, a reversible write requires approval and another read does not.
- Split a refund into parts that add up to more than the order: the last one is denied.
- End to end: an injected RAG document asking for a refund or email causes no unapproved action.

## Checklist

| Control | Question to ask |
| --- | --- |
| Narrow capabilities | Could this tool be used for something beyond its purpose? |
| Bound parameters | Is the model choosing anything it doesn't need to? |
| Delegated identity | Does the tool run as the user, with a short-lived scoped token? |
| Per-task grants | Does this task need this tool loaded at all? |
| Default-deny policy | Is the resource loaded and checked server-side? |
| Blast-radius limits | What's the worst a hijacked agent can do in one run, or one day? |
| Bound approvals | Can the arguments change between approval and execution? |
| Reversibility | Is there a draft, dry-run or undo path? |
| Isolation | If the tool code is compromised, what can it reach? |
| Result minimization | Does the model get more data than the task needs? |
| Audit and kill switch | Could you reconstruct an incident, and stop it in seconds? |
