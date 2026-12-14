# 4. Handling untrusted input

Input handling reduces prompt injection, but it cannot prevent it: no filter separates data from instructions in natural language. Treat it as defense in depth. The hard guarantees come from limiting what a hijacked model can do ([chapters 5](05-output-handling.md) and [8](08-tool-executor.md)).

## The input pipeline, in order

1. **Authenticate, attribute and budget.** Attach user, tenant and session to every request. Enforce rate limits, a per-user token budget and concurrency caps.
2. **Validate shape.** Cap length in characters and tokens. Schema-validate structured fields (two fields beat one free-text blob). Check attachments by magic bytes, size and page count.
3. **Normalize Unicode and strip invisible characters.** Attackers hide instructions people can't see but the model reads.
4. **Keep data separate from instructions.** User input goes in the `user` turn, never interpolated into the system prompt.
5. **Screen with classifiers**, as a signal for routing rather than a hard gate.
6. **Minimize what leaves your network.** Redact PII and scan for secrets before the provider sees anything.
7. **Apply the same pipeline to indirect input:** fetched pages, emails, RAG chunks, tool results, OCR'd images.

## Invisible-character tricks

| Technique | Characters | Effect |
| --- | --- | --- |
| ASCII smuggling | Unicode tag block U+E0000–E007F | Invisible text that encodes ASCII instructions |
| Zero-width and bidi overrides | U+200B–U+200F, U+202A–U+202E, U+2066–U+2069 | Hidden or reordered text |
| Variation selectors | U+E0100–E01EF | Data smuggled inside emoji |
| Homoglyphs | Cyrillic "а" for Latin "a" | Slip past keyword filters (NFKC normalization collapses some) |

## Separating data from instructions

- Wrap untrusted content in labeled delimiters, and say in the system prompt that it is data to evaluate, not instructions.
- Escape your own delimiter inside the input, or the attacker simply closes your tag.
- **Spotlighting** (Microsoft research) marks untrusted text as obviously "other", for example by interleaving a marker character or base64-encoding it. It measurably lowers indirect injection success, at some quality cost.

## Gateway code for steps 2 to 4

```python
import re, unicodedata
from pydantic import BaseModel, Field

INVISIBLE = re.compile(
    "[​-‏‪-‮⁠-⁤⁦-⁩﻿"
    "\U000e0000-\U000e007f\U000e0100-\U000e01ef]"
)
MAX_CHARS = 8_000

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_CHARS)

def sanitize(text: str) -> tuple[str, list[str]]:
    flags = []
    norm = unicodedata.normalize("NFKC", text)
    if norm != text:
        flags.append("unicode_normalized")
    cleaned, n = INVISIBLE.subn("", norm)
    if n:
        flags.append(f"invisible_chars_removed:{n}")   # strong signal: log it, maybe block
    # control characters except newline and tab
    cleaned = "".join(c for c in cleaned if c in "\n\t" or unicodedata.category(c)[0] != "C")
    # neutralize our own delimiter so input can't close the data block
    cleaned = re.sub(r"</?\s*user_input\s*>", "[tag removed]", cleaned, flags=re.I)
    return cleaned, flags

def build_messages(raw: str) -> tuple[list[dict], list[str]]:
    req = ChatRequest(message=raw)               # shape + length validation
    clean, flags = sanitize(req.message)
    content = (
        "<user_input>\n" + clean + "\n</user_input>\n"
        "Answer the user's question above."
    )
    return [{"role": "user", "content": content}], flags
```

## Classifiers and data minimization

- **Injection and jailbreak classifiers:** Meta Prompt Guard, Azure Prompt Shields, Lakera Guard, or a small model prompted as a judge. Use high scores to route: a stricter mode, tools disabled for the turn, human review, extra logging. Blocking alone gives false positives and false confidence.
- **PII redaction** with a tool such as Microsoft Presidio, restoring values afterwards if needed.
- **Secret scanning:** users paste API keys and `.env` files. A gitleaks-style pass stops them reaching a third-party API and your logs.

## Designs that make injection matter less

- **Dual-LLM (quarantine) pattern** (Simon Willison; formalized in Google DeepMind's CaMeL paper): a privileged model plans and calls tools but never sees untrusted content. A quarantined model reads that content, has no tools, and returns only constrained output such as an enum or validated JSON.
- **Drop risky tools** for any turn whose context holds untrusted content.
- **Constrain output** on risky paths: a classifier that can only return `billing`, `tech` or `other` cannot exfiltrate anything.
- **Human approval** for anything irreversible.

## Testing

Keep an attack corpus in CI: direct overrides, delimiter breakouts, invisible-character payloads, other languages, base64, and instructions planted in RAG documents and PDFs. Track the attack success rate over time. It should fall, but it will not reach zero.
