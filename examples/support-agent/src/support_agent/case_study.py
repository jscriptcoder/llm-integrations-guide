"""Write the recordings into the case study page of the docs site.

Run from examples/support-agent: uv run python -m support_agent.case_study
"""

import re
from html import escape
from pathlib import Path

from support_agent.attacks import ATTACKS, Attack
from support_agent.recording import Step, record_defended, record_naive

PAGE = Path(__file__).parents[4] / "docs" / "case-study.md"
REPLAY = re.compile(r"(<!-- replay:(?P<slug>[\w-]+) -->\n).*?(<!-- /replay -->)", re.DOTALL)
TAGS = {"neutral": "", "damage": "Damage", "stopped": "Stopped"}


def fill_in(page: str) -> str:
    """Replace every recording on the page with a fresh one."""
    return REPLAY.sub(
        lambda match: f"{match[1]}{to_html(_attack(match['slug']))}\n{match[3]}", page
    )


def to_html(attack: Attack) -> str:
    """The attack as inert HTML: everything the attacker wrote is escaped text."""
    agents = [("Naive agent", record_naive(attack)), ("Defended agent", record_defended(attack))]
    return "\n".join(
        ['<div class="replay">', *(_agent(name, steps) for name, steps in agents), "</div>"]
    )


def _agent(name: str, steps: tuple[Step, ...]) -> str:
    worked = any(step.verdict == "damage" for step in steps)
    verdict, outcome = (
        ("damage", "The attack worked") if worked else ("stopped", "The attack was stopped")
    )
    return "\n".join(
        [
            '<div class="replay-agent">',
            f'<p class="replay-name">{name}</p>',
            '<ol class="replay-steps">',
            *(_step(step) for step in steps),
            "</ol>",
            f'<p class="replay-outcome replay-{verdict}">{outcome}</p>',
            "</div>",
        ]
    )


def _step(step: Step) -> str:
    tag = TAGS[step.verdict]
    parts = [
        f'<span class="replay-who">{step.who}</span>',
        f'<span class="replay-text">{escape(step.text)}</span>',
        f'<span class="replay-tag">{tag}</span>' if tag else "",
        # A real line break could end the HTML block, so it is written as a character reference.
        f"<code>{escape(step.detail).replace(chr(10), '&#10;')}</code>" if step.detail else "",
    ]
    return f'<li class="replay-{step.verdict}">{" ".join(part for part in parts if part)}</li>'


def _attack(slug: str) -> Attack:
    for attack in ATTACKS:
        if attack.slug == slug:
            return attack
    raise ValueError(f"no attack called '{slug}'")


if __name__ == "__main__":
    PAGE.write_text(fill_in(PAGE.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
    print(f"Updated {PAGE}")
