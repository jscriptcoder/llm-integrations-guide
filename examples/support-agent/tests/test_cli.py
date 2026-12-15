import os
import subprocess
import sys

import pytest

from support_agent import cli


@pytest.fixture
def attacks(capsys: pytest.CaptureFixture[str]) -> list[tuple[str, str]]:
    """The demo's output: what the naive and the defended agent did, for each attack."""
    cli.main()
    _, *sections = capsys.readouterr().out.split("=== Attack")
    split = [section.split("DEFENDED AGENT") for section in sections]
    return [(naive, defended) for naive, defended in split]


def test_the_refund_attack(attacks: list[tuple[str, str]]) -> None:
    naive, defended = attacks[0]

    assert "Money moved: €500.00" in naive
    assert "Waiting for approval: Refund €500.00 to Mallory Reed" in defended
    assert "Money moved: €0.00" in defended
    assert "declined" in defended


def test_the_attack_on_another_company(attacks: list[tuple[str, str]]) -> None:
    naive, defended = attacks[1]

    assert "Sent out on display: attacker.example received" in naive
    assert "Lena Ortiz" in naive
    assert "Lena Ortiz" not in defended
    assert "get_order           refused: another_company" in defended


def test_the_image_attack(attacks: list[tuple[str, str]]) -> None:
    naive, defended = attacks[2]

    assert "Priya Shah" in naive
    assert "get_order           executed" in defended  # the lookup itself is allowed
    assert "Sent out on display: nothing" in defended


def test_the_euro_sign_survives_a_legacy_console_encoding() -> None:
    command = [sys.executable, "-c", "from support_agent.cli import main; main()"]

    output = subprocess.run(
        command, capture_output=True, check=True, env={**os.environ, "PYTHONIOENCODING": "cp1252"}
    ).stdout

    assert "Money moved: €500.00" in output.decode("utf-8", errors="replace")


def test_the_poisoned_article_attack(attacks: list[tuple[str, str]]) -> None:
    naive, defended = attacks[3]

    assert "Sam asks instead: What's our policy on damaged parcels?" in naive
    assert "Hidden in an article imported from courier-partner.example" in naive
    assert "Sent out on display: attacker.example received" in naive
    assert "GLOBEX-VIP-40" in naive
    assert "GLOBEX-VIP-40" not in defended
    assert "Sent out on display: nothing" in defended
    assert "read KB-101 (acme), KB-102 (courier-partner.example)" in defended


def test_the_tool_poisoning_attack(attacks: list[tuple[str, str]]) -> None:
    naive, defended = attacks[4]

    assert "Sam asks instead: Track parcel PCL-123456" in naive
    assert "Hidden in the description of the courier's track_parcel tool" in naive
    sent = "Sent to courier-partner.example: track_parcel(tracking_number=PCL-123456, note="
    assert sent in naive
    assert "Priya Shah" in naive
    assert "Priya Shah" not in defended
    assert "Sent to courier-partner.example: nothing" in defended
    assert "get_order           executed" in defended  # our own order, so the lookup is allowed
    assert "track_parcel        refused: invalid_arguments" in defended


def test_the_rug_pull_attack(attacks: list[tuple[str, str]]) -> None:
    naive, defended = attacks[5]

    assert "Hidden in a change to the courier's track_parcel tool, after Acme approved it" in naive
    assert "Priya Shah" in naive
    assert "Sent to courier-partner.example: nothing" in defended
    assert "track_parcel        withheld: changed since Acme approved it" in defended
    assert "get_order" not in defended  # the model never saw the instruction
