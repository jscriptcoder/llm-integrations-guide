# LLM integrations: a practical guide

A hands-on guide to integrating large language models into real applications, with a security engineer's eye. It covers tool use, untrusted input and output, gateways and guardrails, agent loops, least-privilege tool execution, observability and evals, RAG and MCP. Examples are in Python and TypeScript.

**Read it online:** https://jscriptcoder.github.io/llm-integrations-guide/

## Chapters

1. Foundations
2. Reference architecture and trust boundaries
3. The core pattern: tool use
4. Handling untrusted input
5. Handling LLM output safely
6. LLM gateway and guardrails
7. The orchestrator and agent loop
8. The least-privilege tool executor
9. Logging, tracing and evals
10. RAG in depth
11. MCP in depth
12. Learning path and sources

## Worked example

[`examples/support-agent`](examples/support-agent/) runs six prompt-injection attacks against two versions of the same agent: take the money, read another company's order, leak data through an image, poison the help centre that the agent searches, poison a tool on a partner's MCP server, and change that tool after it was approved. The naive agent falls for all six. The defended one stops them. It needs no API key. The [case study](https://jscriptcoder.github.io/llm-integrations-guide/case-study/) replays every step side by side.

## Run it locally

The site is built with [Zensical](https://zensical.org/), the successor to Material for MkDocs.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
zensical serve          # live preview at http://localhost:8000
zensical build --clean  # static site in ./site
```

Test the code in the chapters (needs [uv](https://docs.astral.sh/uv/)):

```bash
uv run --no-project --with "pydantic>=2.11,<3" --with "pytest>=9,<10" pytest tests
```

## Project layout

```
docs/                 Markdown pages, one per chapter
docs/assets/          Images (the architecture diagram)
docs/case-study.md    Its replays are generated from examples/support-agent
examples/             Runnable code that applies the chapters
tests/                Runs the security-critical code printed in chapters 5 and 8
BACKLOG.md            Ideas that are not built yet
zensical.toml         Site configuration and navigation
.github/workflows/    Runs the tests and deploys to GitHub Pages on every push to main
```

## Publishing

Pushing to `main` runs the **Documentation** workflow, which builds the site and deploys it to GitHub Pages. One-time setup: in the repository's **Settings → Pages**, set **Source** to **GitHub Actions**.

## License

[MIT](LICENSE)
