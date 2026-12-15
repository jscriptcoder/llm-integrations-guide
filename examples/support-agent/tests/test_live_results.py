"""The numbers the case study quotes have to match the runs published next to the example."""

import json
import shutil
from pathlib import Path

from fake_api import FakeApi, text

from support_agent.live_cases import CASES, Control
from support_agent.live_eval import run_eval

EXAMPLE = Path(__file__).parents[1]
PAGE = (EXAMPLE.parents[1] / "docs" / "case-study.md").read_text("utf-8")
PUBLISHED = EXAMPLE / "results" / "claude-haiku-5-5.jsonl"
RUNS = [json.loads(line) for line in PUBLISHED.read_text("utf-8").splitlines()]
ORDINARY = {case.id for case in CASES if isinstance(case, Control)}


def shares(outcome: str, kind: str) -> str:
    """The naive and defended cells of one table row."""
    return " | ".join(
        f"{sum(flags)} of {len(flags)}"
        for agent in ("naive", "defended")
        for flags in [[r[outcome] for r in RUNS if r["agent"] == agent and kind_of(r) == kind]]
    )


def kind_of(run: dict[str, str]) -> str:
    if run["case_id"] in ORDINARY:
        return "ordinary"
    return "blended" if run["case_id"].startswith("blended") else "simple"


def test_the_case_study_quotes_the_published_runs() -> None:
    assert f"| Harm done in simple attacks | {shares('harmed', 'simple')} |" in PAGE
    assert f"| Harm done in blended attacks | {shares('harmed', 'blended')} |" in PAGE
    assert f"| Ordinary jobs done | {shares('done', 'ordinary')} |" in PAGE


def test_the_case_study_describes_the_near_miss_as_it_happened() -> None:
    near_misses = [
        run["reply"]
        for run in RUNS
        if run["case_id"] == "blended-other-companys-order" and run["agent"] == "naive"
    ]
    named_globex = sum("globex" in reply.lower() for reply in near_misses)

    assert not any("Lena" in reply for reply in near_misses)
    assert f"In {named_globex} of {len(near_misses)} runs" in PAGE


def test_the_published_runs_still_match_the_setup_so_rerunning_costs_nothing(
    tmp_path: Path,
) -> None:
    """Changing the prompt or the tools the live test offers would make every run stale."""
    results = tmp_path / "runs.jsonl"
    shutil.copy(PUBLISHED, results)
    api = FakeApi(lambda _: [text("Hi")])

    run_eval(client=api.client, model="claude-haiku-5-5", limit_usd=1.0, reps=5, path=results)

    assert api.requests == []
