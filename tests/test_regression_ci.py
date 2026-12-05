from __future__ import annotations

import pytest

from agentreplay.regression import ci as ci_module
from agentreplay.regression.gate import CaseVerdict, GateReport, Verdict
from agentreplay.regression.runner import RegressionCase
from agentreplay.replay.exceptions import TraceFetchError


def _case(case_id="case-1", priority="P1") -> RegressionCase:
    return RegressionCase(
        case_id=case_id,
        title="a case",
        entrypoint="_regression_runner_fixture:main",
        recorded_input={"query": "hello"},
        tool_spans=[],
        assertion_spec=None,  # no spec -> every trial trivially passes
        priority=priority,
    )


def test_run_gate_fetches_runs_and_reports_results(monkeypatch):
    reported = []

    monkeypatch.setattr(ci_module, "fetch_active_cases", lambda **kw: [_case()])
    monkeypatch.setattr(
        ci_module, "report_result", lambda result, **kw: reported.append((result.case_id, kw))
    )

    outcome = ci_module.run_gate(endpoint="http://x", api_key="k", trials=2, agent_version="sha1")

    assert len(outcome.case_results) == 1
    assert outcome.case_results[0].trials == 2
    assert outcome.report.overall is Verdict.PASS
    assert outcome.report_errors == []
    assert reported[0][0] == "case-1"
    assert reported[0][1]["agent_version"] == "sha1"
    assert reported[0][1]["verdict"] == "pass"


def test_run_gate_propagates_fetch_failure(monkeypatch):
    def _raise(**kw):
        raise TraceFetchError("regression-cases", "boom")

    monkeypatch.setattr(ci_module, "fetch_active_cases", _raise)

    with pytest.raises(TraceFetchError):
        ci_module.run_gate(endpoint="http://x", api_key="k")


def test_run_gate_collects_report_errors_without_failing(monkeypatch):
    monkeypatch.setattr(ci_module, "fetch_active_cases", lambda **kw: [_case()])

    def _raise(result, **kw):
        raise TraceFetchError(result.case_id, "network hiccup")

    monkeypatch.setattr(ci_module, "report_result", _raise)

    outcome = ci_module.run_gate(endpoint="http://x", api_key="k")

    assert outcome.report.overall is Verdict.PASS  # local verdict unaffected
    assert len(outcome.report_errors) == 1
    assert "network hiccup" in outcome.report_errors[0]


def test_render_markdown_report_includes_overall_verdict_and_case_rows(monkeypatch):
    monkeypatch.setattr(ci_module, "fetch_active_cases", lambda **kw: [_case(priority="P0")])
    monkeypatch.setattr(ci_module, "report_result", lambda result, **kw: None)

    outcome = ci_module.run_gate(endpoint="http://x", api_key="k", trials=1)
    report_md = ci_module.render_markdown_report(outcome)

    assert "`pass`" in report_md
    assert "a case" in report_md
    assert "P0" in report_md


def test_render_markdown_report_handles_no_active_cases():
    outcome = ci_module.GateRunOutcome(
        case_results=[], report=ci_module.evaluate_gate([]), report_errors=[]
    )
    report_md = ci_module.render_markdown_report(outcome)
    assert "no active regression cases" in report_md

def test_render_markdown_report_escapes_pipes_and_newlines_in_cells():
    outcome = ci_module.GateRunOutcome(
        case_results=[],
        report=GateReport(
            case_verdicts=[
                CaseVerdict(
                    case_id="case-1",
                    title="Check A | B\nline two",
                    priority="P1",
                    trials=3,
                    passes=1,
                    pass_rate=1 / 3,
                    verdict=Verdict.FAIL,
                    reason="Expected foo | bar\r\nGot baz",
                )
            ],
            overall=Verdict.FAIL,
        ),
        report_errors=[],
    )

    report_md = ci_module.render_markdown_report(outcome)
    table_rows = [line for line in report_md.splitlines() if line.startswith("|")]

    assert len(table_rows) == 3

    data_row = table_rows[2]
    unescaped_pipes = len(data_row.replace("\\|", "")) - len(
        data_row.replace("\\|", "").replace("|", "")
    )
    assert unescaped_pipes == 6
    assert r"Check A \| B line two" in data_row
    assert r"Expected foo \| bar Got baz" in data_row


@pytest.mark.parametrize("bad_trials", [0, -1, -3, False])
def test_run_gate_rejects_nonpositive_trials_before_fetching(monkeypatch, bad_trials):
    called = False

    def _should_not_fetch(**kw):
        nonlocal called
        called = True
        return []

    monkeypatch.setattr(ci_module, "fetch_active_cases", _should_not_fetch)

    with pytest.raises(ValueError, match="positive integer"):
        ci_module.run_gate(endpoint="http://x", api_key="k", trials=bad_trials)

    assert called is False
