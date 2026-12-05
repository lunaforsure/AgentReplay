# AgentReplay quickstart

## 1. Get an API key

Sign in to the dashboard with Google → **My agents** → **Register agent** (name it, e.g.
`support-bot`). Each registered agent gets its own key and its own dashboard. Copy the
API key immediately: only a hash is stored, so it can't be shown again (you can
rotate it any time, which invalidates the old one).

```bash
pip install agentreplay          # extras: agentreplay[anthropic], [openai], [langgraph]
export AGENTREPLAY_API_KEY=ar_...
# Only if you self-host or aren't using the default hosted API:
# export AGENTREPLAY_ENDPOINT=https://your-ingest.example.com
agentreplay doctor
```

`doctor` verifies the key and endpoint and sends a test span (you'll see a
`doctor-…` run in the dashboard). Run it first whenever nothing shows up.

Open the agent's dashboard to browse its activity **hour by hour**: a 24-hour chart per day
(times in your own timezone), a 7-day strip, and a page for every hour with the runs,
tool/LLM calls, timings and errors in it.

**Long-running agents** (servers, bots) keep one run id per process by default, so the hour
pages still split their spans by time, but for a fresh, replayable run every hour use:

```python
agentreplay.init(run_window="hour")   # or AGENTREPLAY_RUN_WINDOW=hour
```

## 2. Record an agent

```python
import agentreplay
agentreplay.init()   # patches anthropic / openai clients that are installed
```

Call it once, before you create your LLM clients' first request. Spans are
batched and sent in a background thread; call `agentreplay.shutdown()` at the
end of short scripts so nothing is left unsent (it also runs at exit).

Optional arguments: `environment=`, `agent_version=` (defaults to the git
SHA), `framework=`, `enabled=False` (no-op mode for tests), `redact=`.
`AGENTREPLAY_PROJECT_ID` is optional — the API key identifies the project.

### Tools

LLM calls are recorded automatically. Wrap your tool functions so they're
recorded too, and so replay can mock them instead of hitting live systems:

```python
@agentreplay.tool
def search_orders(customer_id: str) -> list[dict]:
    ...
```

### Frameworks (what `init()` records without code changes)

Run `agentreplay doctor --entrypoint myagent.main:run` to see which of these are
installed in your environment and to check that replay can import your entrypoint.

| You use | Recorded automatically | Add |
|---|---|---|
| `anthropic`, `openai` (incl. NVIDIA NIM / any OpenAI-compatible server) | every LLM call | `@agentreplay.tool` on your tool functions |
| `litellm` | `completion` / `acompletion` | `@agentreplay.tool` on tools |
| LangChain / LangGraph | every `BaseTool` run (tool spans, replay-mockable) | the callback handler below, for node spans |
| CrewAI | every tool an agent runs; LLM calls via the provider SDK / LiteLLM | nothing. Call `init()` **before** building the Crew |
| OpenAI Agents SDK | LLM calls | `@function_tool` **over** `@agentreplay.tool` |

Call `agentreplay.init()` before the first LLM client call. Code that did
`from litellm import completion` before `init()` keeps the unpatched function.
Don't both auto-wrap and hand-decorate the same LangChain/CrewAI tool (you'd get two spans).

### LangGraph

```python
from agentreplay.adapters.langgraph import AgentReplayCallbackHandler
graph.invoke(state, config={"callbacks": [AgentReplayCallbackHandler()]})
```

### Marking failures

Unhandled exceptions are not detected automatically unless you opt in:

```python
with agentreplay.track():        # or @agentreplay.track
    run_agent()

agentreplay.fail("refund issued without approval")   # explicit failure
```

A failed run is classified automatically (MAST category, diagnosis, culprit
span) and shown in the dashboard.

### Record Claude Code itself

Using Claude Code to build your project? Every prompt and tool call can be recorded
as a run too (inspect it, classify failures). Claude Code is a separate process, so
this uses its hooks rather than SDK patching:

```bash
export AGENTREPLAY_API_KEY=ar_...
agentreplay claude-code install          # adds hooks to .claude/settings.local.json
# restart Claude Code. Optional backfill of an old session:
agentreplay claude-code import ~/.claude/projects/<project>/<session>.jsonl
```

Secrets (API keys, tokens, private keys) are scrubbed from tool output *before* it
leaves your machine, and `AGENTREPLAY_CC_RECORD_PROMPTS=0` drops prompt text. That
scrubbing is pattern matching, not a guarantee, so review before pointing it at
sensitive repos. These runs are an audit trail, not strictly replayable (Claude Code's
own model requests aren't exposed).

## 3. Protect user data

Prompts and tool I/O are stored as recorded. Scrub them before they leave the
process with a `redact=` callback (a function from a span's input/output dict to
a dict):

```python
import re
import agentreplay

# Default "standard" profile: masks known PII/secret field names AND scans free text
# (email, phone, Luhn-checked card numbers, API keys / Bearer tokens / PEM keys, JWT, mod-97 IBAN).
agentreplay.init(redact="standard")                    # or redact=agentreplay.redact_pii
agentreplay.init(redact="strict")                      # also detects SSN, IPv4, compound key names

# Deterministic, reversible-within-run tokenization (keeps distinct values distinguishable
# and fingerprints stable during replay):
redactor = agentreplay.create_redactor(
    profile="standard",
    tokenize=True,
    salt="per-run-secret",
    custom_rules=[agentreplay.CustomRule("ticket", re.compile(r"PROJ-\d+"), "[TICKET]")],
)
agentreplay.init(redact=redactor)

# Field-name-only masking (does not scan free text):
agentreplay.init(redact=agentreplay.redact_fields())
agentreplay.init(redact=agentreplay.redact_fields(["ssn", "card_no"]))
```

Verify a stored run or exported trace JSON has no residual findings:

```bash
agentreplay redact-check <run_id>                      # fetches from ingest API (exits 1 if findings)
agentreplay redact-check trace.json --profile strict   # local file, no API key needed
agentreplay redact-check --file trace.json --json      # machine-readable CI output
```

**Limits:** built-in detectors use deterministic regexes and checksum validation
(Luhn for cards, ISO 7064 mod-97 for IBANs) rather than ML/NLP. Obfuscated text
(e.g. `alice [at] example [dot] com`), lowercase IBANs, unprefixed proprietary
tokens, and bare local phone numbers may be missed, while Luhn-valid IDs or
four-part version strings (`strict` IPv4) can false-positive. See the
`agentreplay.redaction` module docstring for per-detector limits, and report any
redaction bypass privately via [SECURITY.md](SECURITY.md).

## 4. Replay a failure locally

```bash
agentreplay replay <run_id> --entrypoint "myagent.main:run"
```

The entrypoint is a callable that takes no arguments. Every LLM and tool call is
served from the recording, so this makes zero live API calls. If your code now
makes a different call than the recording, you get a `ReplayDivergence` with a
diff instead of silent drift.

## 5. Generate a regression test

In the dashboard, open a failed run → **Generate Test** and enter your entrypoint
(`module.path:function`), or from the CLI:

```bash
agentreplay generate-test <run_id> --entrypoint "myagent.main:run" --output-dir tests/regressions
pytest tests/regressions
```

The test replays your agent with recorded tool outputs and asserts the behaviour
a fixed agent must have (tools it must/must not call, step limits, no exception,
optional LLM-judge rubric). It fails until the bug is fixed.

## 6. Gate pull requests

In the dashboard: open a failed run → **Gate pull requests** → enter the entrypoint →
**Register case**, review the generated test, then **Activate**. New cases start as
`proposed` and never gate CI until activated. The same from the API:

```bash
curl -X POST "$AGENTREPLAY_ENDPOINT/v1/regression-cases" \
  -H "Authorization: Bearer $AGENTREPLAY_API_KEY" -H "Content-Type: application/json" \
  -d '{"run_id": "<run_id>", "entrypoint": "myagent.main:run", "priority": "P0"}'

curl -X PATCH "$AGENTREPLAY_ENDPOINT/v1/regression-cases/<case_id>" \
  -H "Authorization: Bearer $AGENTREPLAY_API_KEY" -H "Content-Type: application/json" \
  -d '{"status": "active"}'
```

(`$AGENTREPLAY_ENDPOINT` is the API base URL; the default hosted one is
`https://agentreplay-ingest.fly.dev`.) Then add the Action — see
[.github/actions/agentreplay-gate/README.md](.github/actions/agentreplay-gate/README.md).
Each PR re-runs every active case 3 times against live LLM calls with tools
mocked; P0 cases must pass 3/3, P1 2/3.

## 7. Govern what your agent may do (optional)

Give the agent an identity and a signed scope manifest; every tool call is checked
against it, violations are denied, recorded, halt the run and lower the agent's trust score.

```bash
pip install 'agentreplay[controlplane]'
agentreplay agent init support-bot --tools lookup_order,issue_refund --max-calls 20 --max-spend 5000
```

```python
import agentreplay
from controlplane.onboard import govern

agentreplay.init()
govern("support-bot",
       allowed_tools=["lookup_order", "issue_refund"],
       constraints={"max_tool_calls_per_task": 20, "max_spend_inr": 5000})
```

`govern()` is safe to call on every start: the agent's Ed25519 key lives in
`~/.agentreplay/agents/<name>.json` (mode 0600, never uploaded; or set
`AGENTREPLAY_AGENT_PRIVATE_KEY` in containers), a new manifest version is only
published when the scope changes. Only tools wrapped by `@agentreplay.tool` (or the
LangChain/CrewAI auto-wrap) can be enforced, and `allowed_tools` must use the recorded
tool names. `agentreplay agent revoke <agent_id> <version>` stops running agents within seconds.
`max_spend_inr` is in rupees and needs a `ToolBinding(amount_arg=...)` to know which
argument is the amount.

## Try it with no API key

`python -m examples.byo_agent.demo` records and replays a plain tool-calling Anthropic
agent offline (canned model responses); `examples/byo_agent/agent.py` is the template
to copy: two lines of AgentReplay in an otherwise ordinary agent.

## Limits (hosted)

- 1,000 spans per request, 5 MB per request body, one span ≤ 1 MB (larger
  spans are dropped client-side with a warning).
- 600 ingest requests/minute and 30 LLM-backed actions (test generation,
  case registration)/hour per project; excess returns `429` with `Retry-After`.
- 5 projects per account.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Nothing in the dashboard | `agentreplay doctor`; check the right project is selected in the header |
| `API key was rejected` on stderr | Key mistyped or rotated — rotate again on the Projects page |
| `429` in stderr | You hit a rate limit; batches are dropped, not retried (v1) |
| Generated test is red with `ConfigurationError` | Fixed in this version: tests no longer need credentials, upgrade the SDK |
| Streaming calls show no output | Known limitation: streaming is recorded as a placeholder |
