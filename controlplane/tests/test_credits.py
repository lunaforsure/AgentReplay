import sys

import pytest

from controlplane.scripts import credits


@pytest.mark.parametrize(
    ("argument", "value"),
    [
        ("--budget", "0"),
        ("--budget", "-1"),
        ("--budget", "nan"),
        ("--budget", "inf"),
        ("--budget", "-inf"),
        ("--prior", "-0.01"),
        ("--prior", "nan"),
        ("--prior", "inf"),
        ("--prior", "-inf"),
    ],
)
def test_rejects_invalid_budget_and_prior(monkeypatch, argument, value):
    monkeypatch.setattr(sys, "argv", ["credits", argument, value])

    with pytest.raises(SystemExit) as exc_info:
        credits.main()

    assert exc_info.value.code == 2


@pytest.mark.parametrize(
    ("prior", "expected_exit_code", "expects_warning"),
    [
        ("60", 0, False),
        ("60.01", 1, True),
    ],
)
def test_valid_budget_preserves_threshold_reporting(
    monkeypatch, capsys, prior, expected_exit_code, expects_warning
):
    monkeypatch.setattr(
        sys,
        "argv",
        ["credits", "--budget", "100", "--prior", prior],
    )
    monkeypatch.setattr(credits.ledger, "load", lambda _: [])

    assert credits.main() == expected_exit_code

    output = capsys.readouterr().out
    assert "of $100.00" in output
    assert ("OVER 60% of budget" in output) is expects_warning