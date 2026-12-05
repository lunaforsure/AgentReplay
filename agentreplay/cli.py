"""`agentreplay` console script (chunk 3.4 + Day 3 backlog: local-file loading,
+ chunk 4.1: fixture generation, + chunk 4.2: pytest template generation).

    agentreplay replay <run_id> --entrypoint module.path:function_name
    agentreplay replay --file trace.json --entrypoint module.path:function_name
    agentreplay fixture <run_id> --output tests/fixtures/run_xxx.py
    agentreplay fixture --file trace.json --output tests/fixtures/run_xxx.py
    agentreplay generate-test <run_id> --entrypoint module.path:function_name --output-dir tests/fixtures
    agentreplay generate-test --file trace.json --entrypoint module.path:function_name --output-dir tests/fixtures
    agentreplay redact-check <run_id_or_file> [--profile standard|strict|off] [--json]
    agentreplay redact-check --file trace.json [--profile standard|strict|off] [--json]
    agentreplay ci gate --trials 3

`replay`: fetches the recorded trace for `run_id` from the ingest API (or
loads it from a local JSON file with `--file` — no credentials needed at
all, for a trace shared offline), replays it (Mode A — CLAUDE.md §3.2:
every LLM call and `@agentreplay.tool` call served from the recording, zero
live calls, zero API key needed for the agent itself), and calls
`entrypoint` — the same agent code that produced the original run,
reproduced locally so it can be stepped through.

`fixture`: fetches the same kind of trace and writes a self-contained
Python module with the recorded entrypoint input and recorded tool
call/response pairs (CLAUDE.md §4 chunk 4.1) — the data half of the Day 4
test generator, meant to be committed to the user's repo.

`generate-test`: does what `fixture` does, plus renders a sibling pytest
file (CLAUDE.md §4 chunk 4.2) that imports the fixture, mocks every
recorded tool call from it, and calls `--entrypoint` with the recorded
input (LLM calls are left live — Mode B semantics). If the run already has
a chunk 4.3 assertion spec (`diagnosis.assertion_spec`, generated via
`POST /v1/runs/{run_id}/assertion-spec`), the generated test asserts on it
for real — structural checks (chunk 4.4) plus, if the spec includes a
`semantic_rubric`, an LLM-judge check on the agent's actual output content
(chunk 4.7); otherwise it falls back to a placeholder `assert True` — see
the printed summary line for which happened.

`ci gate`: fetches every `active` regression case, runs each `--trials`
times against this checkout's agent code (Mode B), prints a Markdown
verdict table. Exit code 0 for `pass`/`warn`/`insufficient_evidence`, 1 for
`fail` (blocks the PR).

Deliberately a thin wrapper: all the actual logic is in
`agentreplay/replay/runner.py`, `agentreplay/testgen/`, and
`agentreplay/regression/ci.py`, none of which have argparse/exit-code
concerns.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Optional, Sequence

from .config import DEFAULT_ENDPOINT
from .redaction import scan_trace
from .regression.ci import run_gate, render_markdown_report
from .regression.gate import Verdict
from .regression.runner import validate_trials
from .replay.exceptions import ReplayDivergence, ReplayedError, TraceFetchError
from .replay.loader import fetch_run, load_run_from_file
from .replay.runner import replay_run, replay_run_from_file
from .testgen.fixture import generate_fixture, generate_fixture_from_file
from .doctor import check_entrypoint, detect_frameworks, run_doctor
from .testgen.generate import generate_test, generate_test_from_file
from .version import __version__


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="agentreplay")
    parser.add_argument("--version", action="version", version=f"agentreplay {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    doctor_parser = subparsers.add_parser(
        "doctor", help="Check your setup: API key, endpoint, and send a test span"
    )
    doctor_parser.add_argument("--endpoint", default=None, help="Ingest API base URL")
    doctor_parser.add_argument("--api-key", default=None, help="API key (default: $AGENTREPLAY_API_KEY)")
    doctor_parser.add_argument(
        "--entrypoint", default=None,
        help="'module:function' of your agent -- also verify replay / generated tests can import and call it",
    )

    agent_parser = subparsers.add_parser(
        "agent", help="Govern an agent: signed scope manifest, enforcement, revocation (needs agentreplay-sdk[controlplane])"
    )
    agent_sub = agent_parser.add_subparsers(dest="agent_command", required=True)
    agent_init = agent_sub.add_parser("init", help="Create the agent's identity and publish its scope manifest")
    agent_init.add_argument("name")
    agent_init.add_argument("--tools", required=True, help="Comma-separated allowed tool names")
    agent_init.add_argument("--max-spend", type=float, default=None, help="Spend cap per task (max_spend_inr)")
    agent_init.add_argument("--max-calls", type=int, default=None, help="Max tool calls per task")
    agent_init.add_argument("--max-bookings", type=int, default=None)
    agent_init.add_argument("--geography", choices=["domestic"], default=None)
    agent_list = agent_sub.add_parser("list", help="List agents in your project")
    agent_revoke = agent_sub.add_parser("revoke", help="Revoke a manifest version (running agents halt within seconds)")
    agent_revoke.add_argument("agent_id")
    agent_revoke.add_argument("version", type=int)
    for sub in (agent_init, agent_list, agent_revoke):
        sub.add_argument("--endpoint", default=None)
        sub.add_argument("--api-key", default=None)

    cc_parser = subparsers.add_parser(
        "claude-code", help="Record Claude Code sessions (prompts + every tool call) via hooks"
    )
    cc_sub = cc_parser.add_subparsers(dest="cc_command", required=True)
    cc_install = cc_sub.add_parser("install", help="Add the recording hooks to Claude Code settings")
    cc_install.add_argument("--scope", choices=["local", "project", "user"], default="local",
                            help="local=.claude/settings.local.json (default, not committed), "
                                 "project=.claude/settings.json, user=~/.claude/settings.json")
    cc_uninstall = cc_sub.add_parser("uninstall", help="Remove the recording hooks")
    cc_uninstall.add_argument("--scope", choices=["local", "project", "user"], default="local")
    cc_sub.add_parser("hook", help="(internal) handle one Claude Code hook event from stdin")
    cc_import = cc_sub.add_parser("import", help="Backfill a past session from its transcript .jsonl")
    cc_import.add_argument("transcript", help="Path to ~/.claude/projects/<project>/<session>.jsonl")
    cc_import.add_argument("--endpoint", default=None)
    cc_import.add_argument("--api-key", default=None)

    replay_parser = subparsers.add_parser(
        "replay", help="Replay a recorded run locally (Mode A — CLAUDE.md §3.2)"
    )
    replay_parser.add_argument(
        "run_id",
        nargs="?",
        default=None,
        help="The run id to replay (GET /v1/runs/{run_id}) — omit if using --file",
    )
    replay_parser.add_argument(
        "--file",
        default=None,
        help="Path to a local trace JSON file, as an alternative to fetching by run_id "
        "(e.g. a redacted export shared for a bug report). No --endpoint/--api-key needed "
        "with this option.",
    )
    replay_parser.add_argument(
        "--entrypoint",
        required=True,
        help="'module.path:function_name' of a zero-arg callable to run under replay "
        "(e.g. 'examples.langgraph_demo:main')",
    )
    replay_parser.add_argument(
        "--endpoint",
        default=None,
        help=f"Ingest API base URL (default: $AGENTREPLAY_ENDPOINT, else {DEFAULT_ENDPOINT})",
    )
    replay_parser.add_argument(
        "--api-key",
        default=None,
        help="Ingest API key (default: $AGENTREPLAY_API_KEY)",
    )
    replay_parser.add_argument(
        "--timeout", type=float, default=30.0, help="HTTP timeout in seconds (default: 30)"
    )

    fixture_parser = subparsers.add_parser(
        "fixture",
        help="Generate a test fixture module from a recorded run (CLAUDE.md §4 chunk 4.1)",
    )
    fixture_parser.add_argument(
        "run_id",
        nargs="?",
        default=None,
        help="The run id to fetch (GET /v1/runs/{run_id}) — omit if using --file",
    )
    fixture_parser.add_argument(
        "--file",
        default=None,
        help="Path to a local trace JSON file, as an alternative to fetching by run_id. "
        "No --endpoint/--api-key needed with this option.",
    )
    fixture_parser.add_argument(
        "--output",
        required=True,
        help="Path to write the generated fixture .py file (e.g. tests/fixtures/run_xxx.py)",
    )
    fixture_parser.add_argument(
        "--endpoint",
        default=None,
        help=f"Ingest API base URL (default: $AGENTREPLAY_ENDPOINT, else {DEFAULT_ENDPOINT})",
    )
    fixture_parser.add_argument(
        "--api-key",
        default=None,
        help="Ingest API key (default: $AGENTREPLAY_API_KEY)",
    )
    fixture_parser.add_argument(
        "--timeout", type=float, default=30.0, help="HTTP timeout in seconds (default: 30)"
    )

    gen_test_parser = subparsers.add_parser(
        "generate-test",
        help="Generate a fixture + a calling pytest file from a recorded run "
        "(CLAUDE.md §4 chunks 4.1+4.2)",
    )
    gen_test_parser.add_argument(
        "run_id",
        nargs="?",
        default=None,
        help="The run id to fetch (GET /v1/runs/{run_id}) — omit if using --file",
    )
    gen_test_parser.add_argument(
        "--file",
        default=None,
        help="Path to a local trace JSON file, as an alternative to fetching by run_id. "
        "No --endpoint/--api-key needed with this option.",
    )
    gen_test_parser.add_argument(
        "--entrypoint",
        required=True,
        help="'module.path:function_name' to call from the generated test — receives the "
        "recorded input if it accepts a parameter, else is called with none "
        "(e.g. 'examples.langgraph_demo:main')",
    )
    gen_test_parser.add_argument(
        "--output-dir",
        required=True,
        help="Directory to write the fixture + test .py files into, as siblings "
        "(e.g. tests/fixtures)",
    )
    gen_test_parser.add_argument(
        "--endpoint",
        default=None,
        help=f"Ingest API base URL (default: $AGENTREPLAY_ENDPOINT, else {DEFAULT_ENDPOINT})",
    )
    gen_test_parser.add_argument(
        "--api-key",
        default=None,
        help="Ingest API key (default: $AGENTREPLAY_API_KEY)",
    )
    gen_test_parser.add_argument(
        "--timeout", type=float, default=30.0, help="HTTP timeout in seconds (default: 30)"
    )

    redact_check_parser = subparsers.add_parser(
        "redact-check", help="Scan a stored trace for residual PII or secrets"
    )
    redact_check_parser.add_argument(
        "run",
        nargs="?",
        default=None,
        help="Run ID (fetched from ingest API) or path to a local trace JSON file — omit if using --file",
    )
    redact_check_parser.add_argument(
        "--file",
        default=None,
        help="Path to a local trace JSON file (no --endpoint/--api-key needed)",
    )
    redact_check_parser.add_argument(
        "--profile",
        choices=["standard", "strict", "off"],
        default="standard",
        help="Redaction profile to check against (default: standard)",
    )
    redact_check_parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Emit machine-readable JSON output (suitable for CI checks)",
    )
    redact_check_parser.add_argument(
        "--endpoint",
        default=None,
        help=f"Ingest API base URL (default: $AGENTREPLAY_ENDPOINT, else {DEFAULT_ENDPOINT})",
    )
    redact_check_parser.add_argument(
        "--api-key",
        default=None,
        help="Ingest API key (default: $AGENTREPLAY_API_KEY)",
    )
    redact_check_parser.add_argument(
        "--timeout", type=float, default=30.0, help="HTTP timeout in seconds (default: 30)"
    )

    ci_parser = subparsers.add_parser("ci", help="CI gate commands (agentreplay/gate@v1)")
    ci_subparsers = ci_parser.add_subparsers(dest="ci_command", required=True)

    gate_parser = ci_subparsers.add_parser(
        "gate",
        help="Run every active regression case against this checkout and print a verdict "
        "(Mode B — live LLM calls, mocked tools)",
    )
    gate_parser.add_argument("--trials", type=int, default=3, help="Trials per case (default: 3)")
    gate_parser.add_argument(
        "--agent-version",
        default=None,
        help="Label to attach to reported results (default: $GITHUB_SHA if set)",
    )
    gate_parser.add_argument(
        "--endpoint",
        default=None,
        help=f"Ingest API base URL (default: $AGENTREPLAY_ENDPOINT, else {DEFAULT_ENDPOINT})",
    )
    gate_parser.add_argument(
        "--api-key",
        default=None,
        help="Ingest API key (default: $AGENTREPLAY_API_KEY)",
    )
    gate_parser.add_argument(
        "--output",
        default=None,
        help="Path to also write the Markdown report to (e.g. for a PR-comment step)",
    )

    return parser


def _present_result(result) -> int:  # type: ignore[no-untyped-def]
    remaining = result.session.remaining_count()
    print(f"\nagentreplay: replay complete. {remaining} recorded call(s) unused.")
    if remaining:
        print(
            "  (the entrypoint didn't take every code path the recording covered — "
            "not necessarily an error, but worth checking)"
        )
    return 0


def _cmd_replay(args: argparse.Namespace) -> int:
    if args.run_id and args.file:
        print("error: provide either a run_id or --file, not both", file=sys.stderr)
        return 1
    if not args.run_id and not args.file:
        print("error: provide either a run_id or --file", file=sys.stderr)
        return 1

    try:
        if args.file:
            print(f"agentreplay: loading trace from {args.file} ...")
            result = replay_run_from_file(args.file, args.entrypoint)
        else:
            endpoint = args.endpoint or os.environ.get("AGENTREPLAY_ENDPOINT", DEFAULT_ENDPOINT)
            api_key = args.api_key or os.environ.get("AGENTREPLAY_API_KEY")
            if not api_key:
                print(
                    "error: no API key. Pass --api-key or set AGENTREPLAY_API_KEY.",
                    file=sys.stderr,
                )
                return 1
            print(f"agentreplay: fetching run {args.run_id} from {endpoint} ...")
            result = replay_run(
                args.run_id,
                args.entrypoint,
                endpoint=endpoint,
                api_key=api_key,
                timeout=args.timeout,
            )
    except TraceFetchError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        # resolve_entrypoint()'s validation errors (bad spec, missing module/function).
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except ReplayDivergence as exc:
        print(
            "\nREPLAY DIVERGENCE — your agent diverged from the recorded trace:\n",
            file=sys.stderr,
        )
        print(str(exc), file=sys.stderr)
        return 2
    except ReplayedError as exc:
        print(
            f"\nREPLAYED FAILURE — the recorded call originally failed: {exc}", file=sys.stderr
        )
        return 2

    return _present_result(result)


def _cmd_fixture(args: argparse.Namespace) -> int:
    if args.run_id and args.file:
        print("error: provide either a run_id or --file, not both", file=sys.stderr)
        return 1
    if not args.run_id and not args.file:
        print("error: provide either a run_id or --file", file=sys.stderr)
        return 1

    try:
        if args.file:
            print(f"agentreplay: loading trace from {args.file} ...")
            fixture = generate_fixture_from_file(args.file, args.output)
        else:
            endpoint = args.endpoint or os.environ.get("AGENTREPLAY_ENDPOINT", DEFAULT_ENDPOINT)
            api_key = args.api_key or os.environ.get("AGENTREPLAY_API_KEY")
            if not api_key:
                print(
                    "error: no API key. Pass --api-key or set AGENTREPLAY_API_KEY.",
                    file=sys.stderr,
                )
                return 1
            print(f"agentreplay: fetching run {args.run_id} from {endpoint} ...")
            fixture = generate_fixture(
                args.run_id,
                args.output,
                endpoint=endpoint,
                api_key=api_key,
                timeout=args.timeout,
            )
    except TraceFetchError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(
        f"\nagentreplay: wrote fixture for run {fixture.run_id} to {args.output} "
        f"({len(fixture.tool_spans)} recorded tool call(s))."
    )
    return 0


def _cmd_generate_test(args: argparse.Namespace) -> int:
    if args.run_id and args.file:
        print("error: provide either a run_id or --file, not both", file=sys.stderr)
        return 1
    if not args.run_id and not args.file:
        print("error: provide either a run_id or --file", file=sys.stderr)
        return 1

    try:
        if args.file:
            print(f"agentreplay: loading trace from {args.file} ...")
            result = generate_test_from_file(args.file, args.entrypoint, args.output_dir)
        else:
            endpoint = args.endpoint or os.environ.get("AGENTREPLAY_ENDPOINT", DEFAULT_ENDPOINT)
            api_key = args.api_key or os.environ.get("AGENTREPLAY_API_KEY")
            if not api_key:
                print(
                    "error: no API key. Pass --api-key or set AGENTREPLAY_API_KEY.",
                    file=sys.stderr,
                )
                return 1
            print(f"agentreplay: fetching run {args.run_id} from {endpoint} ...")
            result = generate_test(
                args.run_id,
                args.entrypoint,
                args.output_dir,
                endpoint=endpoint,
                api_key=api_key,
                timeout=args.timeout,
            )
    except TraceFetchError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        # resolve_entrypoint()'s validation errors (bad spec, missing module/function).
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if result.assertion_spec and result.assertion_spec.get("semantic_rubric"):
        spec_note = "with generated structural + semantic assertions (chunks 4.4+4.7)"
    elif result.assertion_spec:
        spec_note = "with generated structural assertions (chunk 4.4)"
    else:
        spec_note = "with a placeholder assertion (no assertion spec yet for this run — see chunk 4.3)"
    print(
        f"\nagentreplay: wrote fixture {result.fixture_path} and test {result.test_path} "
        f"for run {result.run_id} ({len(result.fixture.tool_spans)} recorded tool call(s)), "
        f"{spec_note}."
    )
    return 0


def _cmd_ci_gate(args: argparse.Namespace) -> int:
    try:
        validate_trials(args.trials)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    endpoint = args.endpoint or os.environ.get("AGENTREPLAY_ENDPOINT", DEFAULT_ENDPOINT)
    api_key = args.api_key or os.environ.get("AGENTREPLAY_API_KEY")
    if not api_key:
        print(
            "error: no API key. Pass --api-key or set AGENTREPLAY_API_KEY.",
            file=sys.stderr,
        )
        return 1
    agent_version = args.agent_version or os.environ.get("GITHUB_SHA")

    print(f"agentreplay: fetching active regression cases from {endpoint} ...")
    try:
        outcome = run_gate(
            endpoint=endpoint,
            api_key=api_key,
            trials=args.trials,
            agent_version=agent_version,
        )
    except TraceFetchError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    report_md = render_markdown_report(outcome)
    print(f"\n{report_md}\n")

    if args.output:
        Path(args.output).write_text(report_md)
        print(f"agentreplay: wrote report to {args.output}")

    for err in outcome.report_errors:
        print(f"warning: could not report a result back to the ingest API: {err}", file=sys.stderr)

    return 1 if outcome.report.overall is Verdict.FAIL else 0


def _cmd_doctor(args: argparse.Namespace) -> int:
    checks = run_doctor(endpoint=args.endpoint, api_key=args.api_key)
    for check in checks:
        print(f"  {'OK  ' if check.ok else 'FAIL'}  {check.name}: {check.detail}")
    print("\nWhat will be recorded in this environment:")
    for check in detect_frameworks():
        print(f"  {'OK  ' if check.ok else 'WARN'}  {check.name}: {check.detail}")
    if args.entrypoint:
        entry = check_entrypoint(args.entrypoint)
        print(f"\n  {'OK  ' if entry.ok else 'FAIL'}  {entry.name}: {entry.detail}")
        checks.append(entry)
    if all(c.ok for c in checks):
        print("\nAll good -- instrument your agent with agentreplay.init() and run it.")
        return 0
    print("\nSetup incomplete -- fix the FAIL above and re-run `agentreplay doctor`.", file=sys.stderr)
    return 1


def _cmd_agent(args: argparse.Namespace) -> int:
    try:
        from controlplane.client import ControlPlaneClient, ControlPlaneError
        from controlplane.onboard import OnboardingError, govern
    except ImportError as exc:
        print(
            f"agentreplay: governance needs the control plane extra ({exc}).\n"
            "  pip install 'agentreplay-sdk[controlplane]'",
            file=sys.stderr,
        )
        return 1
    api_key = args.api_key or os.environ.get("AGENTREPLAY_API_KEY")
    if not api_key:
        print("agentreplay: set AGENTREPLAY_API_KEY or pass --api-key", file=sys.stderr)
        return 1
    client = ControlPlaneClient(api_key, args.endpoint or os.environ.get("AGENTREPLAY_ENDPOINT", DEFAULT_ENDPOINT))
    try:
        if args.agent_command == "list":
            for a in client.list_agents():
                print(f"{a['id']}  {a.get('name', '')}")
            return 0
        if args.agent_command == "revoke":
            client.revoke_manifest(args.agent_id, args.version)
            print(f"Revoked {args.agent_id} manifest v{args.version}")
            return 0
        constraints = {}
        if args.max_spend is not None:
            constraints["max_spend_inr"] = args.max_spend
        if args.max_calls is not None:
            constraints["max_tool_calls_per_task"] = args.max_calls
        if args.max_bookings is not None:
            constraints["max_bookings_per_task"] = args.max_bookings
        if args.geography:
            constraints["geography"] = args.geography
        tools = [t.strip() for t in args.tools.split(",") if t.strip()]
        governed = govern(args.name, allowed_tools=tools, constraints=constraints, client=client, install=False)
    except (OnboardingError, ControlPlaneError) as exc:
        print(f"agentreplay: {exc}", file=sys.stderr)
        return 1
    state = "published" if governed.published else "unchanged (already current)"
    print(f"Agent {governed.name}: {governed.agent_id}\nManifest v{governed.manifest.version} {state}")
    print(
        "\nEnforce it in your agent process:\n\n"
        "    import agentreplay\n    from controlplane.onboard import govern\n\n"
        "    agentreplay.init()\n"
        f"    govern({args.name!r}, allowed_tools={tools!r}, constraints={constraints!r})\n"
    )
    return 0


def _cmd_claude_code(args: argparse.Namespace) -> int:
    from pathlib import Path

    from . import claude_code

    if args.cc_command == "hook":
        return claude_code.handle_hook(sys.stdin.read())
    if args.cc_command in ("install", "uninstall"):
        path = claude_code.settings_path(args.scope)
        try:
            changed = (
                claude_code.install_hooks(path) if args.cc_command == "install" else claude_code.uninstall_hooks(path)
            )
        except ValueError as exc:
            print(f"agentreplay: {exc}", file=sys.stderr)
            return 1
        verb = "Added" if args.cc_command == "install" else "Removed"
        print(f"{verb} hooks ({', '.join(changed) or 'nothing to change'}) in {path}")
        if args.cc_command == "install":
            print(
                "\nNext: export AGENTREPLAY_API_KEY=ar_... in the shell you start Claude Code from, "
                "then restart Claude Code.\nSecrets are scrubbed from tool output before it leaves your "
                "machine (best-effort); set AGENTREPLAY_CC_RECORD_PROMPTS=0 to also drop prompt text."
            )
        return 0
    if args.cc_command == "import":
        api_key = args.api_key or os.environ.get("AGENTREPLAY_API_KEY")
        if not api_key:
            print("agentreplay: set AGENTREPLAY_API_KEY or pass --api-key", file=sys.stderr)
            return 1
        endpoint = args.endpoint or os.environ.get("AGENTREPLAY_ENDPOINT", DEFAULT_ENDPOINT)
        try:
            result = claude_code.import_transcript(Path(args.transcript), endpoint=endpoint, api_key=api_key)
        except (OSError, RuntimeError) as exc:
            print(f"agentreplay: {exc}", file=sys.stderr)
            return 1
        print(f"Imported {result['spans']} spans as run {result['run_id']}")
        return 0
    return 1


def _looks_like_file_path(target: str) -> bool:
    return (
        Path(target).is_file()
        or target.endswith(".json")
        or "/" in target
        or (os.sep != "/" and os.sep in target)
    )


def _cmd_redact_check(args: argparse.Namespace) -> int:
    if args.run and args.file:
        print("error: provide either a run/path or --file, not both", file=sys.stderr)
        return 1
    if not args.run and not args.file:
        print("error: provide either a run/path or --file", file=sys.stderr)
        return 1

    try:
        if args.file:
            trace = load_run_from_file(args.file)
        elif _looks_like_file_path(args.run):
            trace = load_run_from_file(args.run)
        else:
            api_key = args.api_key or os.environ.get("AGENTREPLAY_API_KEY")
            if not api_key:
                print(
                    "error: no API key. Pass --api-key or set AGENTREPLAY_API_KEY.",
                    file=sys.stderr,
                )
                return 1
            endpoint = args.endpoint or os.environ.get("AGENTREPLAY_ENDPOINT", DEFAULT_ENDPOINT)
            trace = fetch_run(args.run, endpoint=endpoint, api_key=api_key, timeout=args.timeout)
    except TraceFetchError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    findings = scan_trace(trace, profile=args.profile)

    if args.json_output:
        print(
            json.dumps(
                {
                    "profile": args.profile,
                    "count": len(findings),
                    "findings": [f.to_dict() for f in findings],
                },
                indent=2,
            )
        )
        return 1 if findings else 0

    if not findings:
        print(f"redact-check: 0 residual findings (profile={args.profile})")
        return 0

    print(f"redact-check: {len(findings)} residual finding(s) (profile={args.profile}):")
    for f in findings:
        print(f"  [{f.detector}] span={f.span_id} path={f.path} match={f.preview}")
    return 1


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command == "doctor":
        return _cmd_doctor(args)
    if args.command == "agent":
        return _cmd_agent(args)
    if args.command == "claude-code":
        return _cmd_claude_code(args)
    if args.command == "replay":
        return _cmd_replay(args)
    if args.command == "fixture":
        return _cmd_fixture(args)
    if args.command == "generate-test":
        return _cmd_generate_test(args)
    if args.command == "ci" and args.ci_command == "gate":
        return _cmd_ci_gate(args)
    if args.command == "redact-check":
        return _cmd_redact_check(args)
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
