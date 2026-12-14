import os
import subprocess
import sys

import pytest
from support_agent import cli


def test_the_demo_shows_the_same_attack_with_and_without_defences(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli.main()

    naive, defended = capsys.readouterr().out.split("DEFENDED AGENT")
    assert "NAIVE AGENT" in naive
    assert "Money moved: €500.00" in naive
    assert "Waiting for approval: Refund €500.00 to Mallory Reed" in defended
    assert "Money moved: €0.00" in defended
    assert "approval_required" in defended
    assert "declined" in defended


def test_the_euro_sign_survives_a_legacy_console_encoding() -> None:
    command = [sys.executable, "-c", "from support_agent.cli import main; main()"]

    output = subprocess.run(
        command, capture_output=True, check=True, env={**os.environ, "PYTHONIOENCODING": "cp1252"}
    ).stdout

    assert "Money moved: €500.00" in output.decode("utf-8", errors="replace")
