# AGENTS.md

A hands-on guide to integrating LLMs into real applications, written from a security engineer's point of view. It is mostly prose: 12 Markdown chapters published as a static site with [Zensical](https://zensical.org/) to GitHub Pages. The chapters cover tool use, untrusted input and output, gateways, agent loops, least-privilege tool execution, evals, RAG and MCP. A runnable Python example backs up the claims. [README.md](README.md) has the reader-facing overview.

## Layout

- `docs/`: one Markdown page per chapter (`01-foundations.md` … `12-learning-path.md`), plus `case-study.md`. `zensical.toml` sets the navigation.
- `examples/support-agent/`: a Python package (uv, strict pyright) that runs prompt-injection attacks against a naive agent and a defended one. A scripted, "already hijacked" model stands in for the LLM, so it needs no API key.
- `tests/test_chapter_code.py`: takes the Python blocks printed in chapters 5 and 8 from the Markdown and tests them.
- `BACKLOG.md`: ideas that are not built yet. Delete an item when it ships.

## Commands

```bash
# Site
pip install -r requirements.txt
zensical serve                       # preview at http://localhost:8000

# Code printed in the chapters
uv run --no-project --with "pydantic>=2.11,<3" --with "pytest>=9,<10" pytest tests

# Support agent example (run from examples/support-agent)
uv run --locked pytest
uv run --locked pyright
uv run python -m support_agent.case_study   # regenerate the case study replays
```

CI (`.github/workflows/tests.yml`) runs the three test and type-check commands. A push to `main` also deploys the site.

## Things to know before editing

- **Chapter code is tested where it is printed.** The tests find a code block by its `## Heading` in the chapter. They run the first Python block under that heading. Renaming the heading, or adding a Python block between it and the tested one, breaks the tests.
- **The case study is generated.** After changing an agent or an attack, regenerate `docs/case-study.md`. A test fails if it is stale.
- **`support_agent.live_eval` calls the Claude API and costs money.** Don't run it without asking. `--list` is free. `results/*.jsonl` holds real results that runs build on, so don't overwrite or delete them.
- **Writing style:** plain, short sentences and concrete examples. Each defence comes with the attack it stops. Match the tone of the chapter you are editing.
