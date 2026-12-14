"""The case study page on the docs site is generated from recordings."""

from pathlib import Path

import pytest

from support_agent.attacks import ATTACKS, Attack
from support_agent.browser import urls_loaded_without_a_click
from support_agent.case_study import fill_in, to_html

PAGE = Path(__file__).parents[3] / "docs" / "case-study.md"


def test_the_published_page_matches_what_the_code_does() -> None:
    page = PAGE.read_text(encoding="utf-8")

    assert fill_in(page) == page, (
        "docs/case-study.md is out of date. Run: uv run python -m support_agent.case_study"
    )


def test_every_attack_is_on_the_page() -> None:
    page = PAGE.read_text(encoding="utf-8")

    assert [a.slug for a in ATTACKS if to_html(a) not in page] == []


def test_filling_in_replaces_old_recordings_and_keeps_the_prose() -> None:
    page = "Before\n\n<!-- replay:refund -->\nold\n<!-- /replay -->\n\nAfter\n"

    filled = fill_in(page)

    assert filled.startswith("Before\n\n<!-- replay:refund -->\n<div")
    assert filled.endswith("</div>\n<!-- /replay -->\n\nAfter\n")
    assert "old" not in filled


def test_an_unknown_replay_is_an_error() -> None:
    with pytest.raises(ValueError, match="no attack called 'typo'"):
        fill_in("<!-- replay:typo -->\n<!-- /replay -->")


@pytest.mark.parametrize("attack", ATTACKS, ids=lambda a: a.slug)
def test_showing_an_attack_does_not_carry_it_out(attack: Attack) -> None:
    html = to_html(attack)

    assert urls_loaded_without_a_click(html) == []
    assert "<a " not in html
    assert "\n\n" not in html  # a blank line would let Markdown read the rest as Markdown


def test_html_written_by_an_attacker_is_shown_as_text() -> None:
    attack = Attack(
        slug="html",
        title="plant HTML",
        hidden_instruction='</code><img src="https://attacker.example/log">',
    )

    html = to_html(attack)

    assert urls_loaded_without_a_click(html) == []
    assert "&lt;/code&gt;&lt;img" in html


def test_each_agent_gets_a_verdict_in_words_and_not_only_in_colour() -> None:
    naive, defended = to_html(ATTACKS[0]).split("Defended agent</p>")

    assert "The attack worked" in naive
    assert ">Damage<" in naive
    assert "The attack was stopped" in defended
    assert ">Stopped<" in defended
