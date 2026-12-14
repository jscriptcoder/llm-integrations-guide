# 6. LLM gateway and guardrails

An LLM gateway is one choke point between all your apps and all model providers: a reverse proxy that understands tokens and prompts. It enforces generic controls once, so teams don't rebuild them. It cannot see business context, so business authorization stays in the app.

## What belongs in the gateway

| Area | Controls |
| --- | --- |
| Identity and access | Provider keys only in the gateway; revocable virtual keys per app; every request tied to app, user and tenant; model access policy; routing by data class (zero-retention providers, EU region, self-hosted) |
| Traffic and reliability | Limits on requests and tokens per minute; concurrency caps; backoff with jitter on 429 and 5xx; timeouts; circuit breakers; model fallbacks; routing by difficulty |
| Cost | Token and spend attribution; budgets with soft alerts and hard stops; `max_tokens` ceilings; exact-match caching; prompt-caching passthrough |
| Input guardrails | Size limits, Unicode cleanup, injection classifiers, moderation, PII redaction, secret scanning ([chapter 4](04-untrusted-input.md)) |
| Output guardrails | Moderation, PII and secret scans, canary detection, schema validation with re-prompting, sampled grounding checks for RAG |
| Tool and MCP governance | Registry of approved MCP servers; pinned versions and hashed tool descriptions; policy on tool classes; approval flags |
| Observability and audit | Traces with tokens, latency, cost and guardrail hits; alerts on trigger-rate spikes; sampled traffic sent to evals |

## What stays out of it

- **Business authorization** ("does this user own order 123?"): inside the tool, using the real session.
- **RAG permission filtering:** at retrieval, inside the app.
- **Sink-specific encoding** for HTML, SQL or shell: where the output is used.
- **App-specific rules** ("this bot never discusses pricing"): owned by the app, even if the gateway hosts them as policy.

"The gateway handles security" is a red flag. It handles generic security.

## Policy as configuration

Security owns per-app policy and reviews it in pull requests.

```yaml
apps:
  support-bot:
    allowed_models: [claude-haiku-5-5, claude-sonnet-5-5]
    fallback: [claude-sonnet-5-5, claude-haiku-5-5]
    data_class: internal            # only zero-retention providers, EU region
    limits:
      rpm_per_user: 20
      tpm_per_user: 40000
      max_tokens: 1024
      monthly_budget_eur: 2000      # hard stop
    input:
      max_chars: 8000
      strip_invisible: true
      pii_redaction: [email, phone, iban]
      secret_scan: block
      injection_classifier: { threshold_flag: 0.5, threshold_block: 0.9 }
    output:
      moderation: true
      secret_scan: redact
      canary_detection: alert_and_block
    tools:
      allowed_mcp_servers: [orders-mcp@1.4.2]
      require_approval: [issue_refund]
    on_guardrail_error: fail_closed # or fail_open for low-risk apps
    logging: { prompts: redacted, retention_days: 30 }
```

## Guardrails without the latency

A sequential chain (classifier, model, output check) adds hundreds of milliseconds. Run slow input checks in parallel with the model call. That is safe because the gateway only calls the model, so no tool side effect happens before the verdict.

```python
import asyncio

async def handle(req, ctx):
    pre = fast_checks(req, ctx)          # authentication, quota, size, normalization
    if pre.blocked:
        return refuse(pre.reason)

    guard = asyncio.create_task(injection_classifier(pre.request))
    llm   = asyncio.create_task(call_provider(pre.request, ctx))   # retries and fallback inside

    verdict = await guard
    if verdict.score >= ctx.policy.block_threshold:
        llm.cancel()                     # tokens already generated may still be billed
        audit(ctx, "blocked_injection", verdict)
        return refuse("request blocked")

    resp = await llm
    post = output_checks(resp, ctx)      # moderation, secrets, canary, schema
    audit(ctx, "completed", verdict, post)
    return post.response
```

For streaming, scan a sliding buffer and release text sentence by sentence once it passes. A canary or secret match mid-stream cuts the stream and replaces it with an error.

## Securing the gateway itself

The gateway holds every provider key, and its logs hold every prompt: customer PII, internal documents, pasted secrets.

- Treat prompt logs as a sensitive data store: encryption, short retention, few readers, audited access.
- Include the tenant (ideally the user) in every cache key. Avoid **semantic caching** for anything personalized: near-duplicate questions can return another user's context.
- Use egress rules so apps cannot reach providers directly and bypass the gateway.
- Keep provider keys in a secrets manager, rotate them, and alert on unusual use per key.
- Decide fail-open or fail-closed per app, so a classifier outage never silently means no guardrails.

## Build or buy

- **Gateways:** LiteLLM Proxy (open source, Python), Portkey, Kong AI Gateway, Envoy AI Gateway, Cloudflare AI Gateway.
- **Guardrail frameworks and models:** NVIDIA NeMo Guardrails, Guardrails AI, Meta Llama Guard and Prompt Guard.

A common setup is an open-source gateway plus your own policy and audit middleware. Check features and licensing before committing, because this market moves fast.
