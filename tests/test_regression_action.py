from __future__ import annotations

import os
import re
import stat
import subprocess
import tempfile
import textwrap
from pathlib import Path
from typing import Dict, Optional, Tuple

ACTION_YML = (
    Path(__file__).resolve().parent.parent
    / ".github"
    / "actions"
    / "agentreplay-gate"
    / "action.yml"
)


def _load_action() -> str:
    return ACTION_YML.read_text(encoding="utf-8")


def _extract_gate_script(action_text: str) -> str:
    match = re.search(
        r"- name: Run regression gate\n"
        r".*?"
        r"^\s+run: \|\n"
        r"((?:^[ \t]{8}.*\n|^\s*\n)+)"
        r"^\s+- name: Post PR comment\b",
        action_text,
        flags=re.MULTILINE | re.DOTALL,
    )
    assert match, "Could not locate Run regression gate script in action.yml"
    assert "continue-on-error" not in action_text, "action.yml must not hide gate failures"
    return textwrap.dedent(match.group(1))


def _extract_comment_if(action_text: str) -> str:
    match = re.search(
        r"- name: Post PR comment\n\s+if: \$\{\{\s*(.+?)\s*\}\}",
        action_text,
    )
    assert match, "Could not locate Post PR comment if-condition in action.yml"
    return match.group(1)


_REQUIRED_COMMENT_TERMS = (
    "(success() || failure())",
    "inputs.post-comment == 'true'",
    "github.event_name == 'pull_request'",
    "steps.gate.outputs.report-path != ''",
)


def _eval_comment_condition(
    expr: str,
    *,
    gate_succeeded: bool,
    cancelled: bool = False,
    post_comment: str = "true",
    event_name: str = "pull_request",
    outputs: Dict[str, str],
) -> bool:
    """Verify and evaluate the `Post PR comment` `if:` expression without `eval()`."""
    clauses = [part.strip() for part in expr.split("&&")]
    for term in _REQUIRED_COMMENT_TERMS:
        assert term in clauses, f"Missing required condition {term!r} in {expr!r}"
    assert len(clauses) == len(_REQUIRED_COMMENT_TERMS), (
        f"Unexpected clauses in {expr!r}: {clauses!r}"
    )

    success = not cancelled and gate_succeeded
    failure = not cancelled and not gate_succeeded
    return (
        (success or failure)
        and post_comment == "true"
        and event_name == "pull_request"
        and outputs.get("report-path", "") != ""
    )


def _parse_github_output(path: Path) -> Dict[str, str]:
    outputs: Dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            outputs[key] = value
    return outputs


def _run_gate_step(
    stub_script_body: str,
    *,
    trials: str = "3",
    sha: str = "deadbeef",
    preexisting_report: Optional[str] = None,
) -> Tuple[subprocess.CompletedProcess, Dict[str, str], str, Path, bool]:
    action_text = _load_action()
    gate_script = _extract_gate_script(action_text)
    gate_script = (
        gate_script.replace("${{ inputs.trials }}", trials).replace("${{ github.sha }}", sha)
    )
    assert "${{" not in gate_script, f"Unresolved template expression in script:\n{gate_script}"

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        bin_dir = tmp_path / "bin"
        workdir = tmp_path / "workspace"
        bin_dir.mkdir()
        workdir.mkdir()

        stub = bin_dir / "agentreplay"
        stub.write_text("#!/usr/bin/env bash\n" + stub_script_body, encoding="utf-8")
        stub.chmod(stub.stat().st_mode | stat.S_IXUSR)

        if preexisting_report is not None:
            (workdir / "agentreplay-gate-report.md").write_text(preexisting_report, encoding="utf-8")

        github_output = tmp_path / "github_output"
        github_output.touch()
        github_summary = tmp_path / "github_summary"
        github_summary.touch()

        env = {
            **os.environ,
            "PATH": f"{bin_dir}:{os.environ.get('PATH', '')}",
            "GITHUB_OUTPUT": str(github_output),
            "GITHUB_STEP_SUMMARY": str(github_summary),
        }

        proc = subprocess.run(
            ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", gate_script],
            cwd=str(workdir),
            env=env,
            capture_output=True,
            text=True,
        )
        outputs = _parse_github_output(github_output)
        summary = github_summary.read_text(encoding="utf-8")
        expected_report = (workdir / "agentreplay-gate-report.md").resolve()
        report_exists = expected_report.is_file() and expected_report.stat().st_size > 0
        return proc, outputs, summary, expected_report, report_exists


def test_failed_gate_with_valid_report_preserves_failure_and_allows_comment():
    report_body = (
        "## AgentReplay regression gate — ❌ `fail`\n\n"
        "| Priority | Case | Pass rate | Verdict | Reason |\n"
        "|---|---|---|---|---|\n"
        "| P0 | c0 | 0/3 | ❌ fail | regressed |\n"
    )
    proc, outputs, summary, expected_report, report_exists = _run_gate_step(
        f"cat <<'EOF' > agentreplay-gate-report.md\n{report_body}EOF\nexit 1\n"
    )

    assert proc.returncode == 1
    assert report_exists is True
    assert outputs["verdict"] == "fail"
    assert Path(outputs["report-path"]).resolve() == expected_report
    assert report_body in summary

    comment_if = _extract_comment_if(_load_action())
    assert _eval_comment_condition(comment_if, gate_succeeded=False, outputs=outputs) is True


def test_failed_gate_without_report_skips_comment_and_clears_stale_report():
    proc, outputs, summary, _, report_exists = _run_gate_step(
        "echo 'auth error' >&2\nexit 1\n",
        preexisting_report="## AgentReplay regression gate — ✅ `pass`\n",
    )

    assert proc.returncode == 1
    assert report_exists is False
    assert outputs == {"verdict": "unknown"}
    assert "report-path" not in outputs
    assert summary == ""

    comment_if = _extract_comment_if(_load_action())
    assert _eval_comment_condition(comment_if, gate_succeeded=False, outputs=outputs) is False


def test_empty_report_does_not_expose_path_and_skips_comment():
    proc, outputs, summary, _, report_exists = _run_gate_step(
        ": > agentreplay-gate-report.md\nexit 1\n",
    )

    assert proc.returncode == 1
    assert report_exists is False
    assert outputs == {"verdict": "unknown"}
    assert "report-path" not in outputs
    assert summary == ""

    comment_if = _extract_comment_if(_load_action())
    assert _eval_comment_condition(comment_if, gate_succeeded=False, outputs=outputs) is False


def test_passing_gate_with_report_sets_outputs_and_allows_comment():
    report_body = "## AgentReplay regression gate — ✅ `pass`\n"
    proc, outputs, summary, expected_report, report_exists = _run_gate_step(
        f"cat <<'EOF' > agentreplay-gate-report.md\n{report_body}EOF\nexit 0\n"
    )

    assert proc.returncode == 0
    assert report_exists is True
    assert outputs["verdict"] == "pass"
    assert Path(outputs["report-path"]).resolve() == expected_report
    assert report_body in summary

    comment_if = _extract_comment_if(_load_action())
    assert _eval_comment_condition(comment_if, gate_succeeded=True, outputs=outputs) is True


def test_post_comment_false_skips_comment_on_pass_and_fail():
    comment_if = _extract_comment_if(_load_action())
    outputs = {"verdict": "fail", "report-path": "/tmp/agentreplay-gate-report.md"}

    assert (
        _eval_comment_condition(
            comment_if, gate_succeeded=False, post_comment="false", outputs=outputs
        )
        is False
    )
    assert (
        _eval_comment_condition(
            comment_if, gate_succeeded=True, post_comment="false", outputs={"verdict": "pass", "report-path": "/tmp/agentreplay-gate-report.md"}
        )
        is False
    )
    assert (
        _eval_comment_condition(
            comment_if, gate_succeeded=False, cancelled=True, outputs=outputs
        )
        is False
    )
