# Roadmap

This roadmap groups the project's open issues by milestone, in planned order. It is a snapshot taken on 4 December 2026; the milestones and issues on GitHub are the source of truth.

## v0.1 - Public launch

Everything required before announcing publicly: installable, deployable, self-hostable, safe.

| Issue | Title | Priority | Area |
|---|---|---|---|
| [#100](https://github.com/ritankarsaha/AgentReplay/issues/100) | Apply pending database migrations (0006-0008) to production with backup and rollback plan | P0 | infra |
| [#101](https://github.com/ritankarsaha/AgentReplay/issues/101) | Hosted ingest returns HTTP 500 instead of 401 for an invalid API key | P0 | ingest |
| [#102](https://github.com/ritankarsaha/AgentReplay/issues/102) | Publish the SDK to PyPI with trusted publishing and a tested release workflow | P0 | sdk, ci |
| [#103](https://github.com/ritankarsaha/AgentReplay/issues/103) | Resolve the licence status of `controlplane/` and make the licence map unambiguous | P0 | docs |
| [#104](https://github.com/ritankarsaha/AgentReplay/issues/104) | Triage and merge the open Dependabot PRs; widen the test matrix for LangChain/LangGraph 1.x | P0 | ci |
| [#105](https://github.com/ritankarsaha/AgentReplay/issues/105) | Self-hosting: one-command `docker compose up` for the full stack | P0 | docs, infra |
| [#106](https://github.com/ritankarsaha/AgentReplay/issues/106) | Click-test the viewer end to end with Playwright against a seeded ingest | P0 | web, testing |
| [#107](https://github.com/ritankarsaha/AgentReplay/issues/107) | Production infrastructure hardening: managed database, backups, monitoring and a status page | P0 | infra |
| [#44](https://github.com/ritankarsaha/AgentReplay/issues/44) | Add a PostgreSQL migration smoke test to CI | P1 | ingest, ci, testing |
| [#59](https://github.com/ritankarsaha/AgentReplay/issues/59) | Document local dashboard and ingest setup together | P1 | docs |
| [#75](https://github.com/ritankarsaha/AgentReplay/issues/75) | Verify the oldest advertised Python versions with an installed-SDK smoke test | P1 | sdk, ci, testing |
| [#82](https://github.com/ritankarsaha/AgentReplay/issues/82) | Add an ingest readiness check that verifies database access | P1 | ingest, infra |
| [#142](https://github.com/ritankarsaha/AgentReplay/issues/142) | Contributor experience: devcontainer, Makefile, ROADMAP, MAINTAINERS and triage labels | P1 | docs |
| [#143](https://github.com/ritankarsaha/AgentReplay/issues/143) | Instrument the onboarding funnel and add an `init-project` scaffold (time-to-first-trace under 10 minutes) | P1 | sdk, web |
| [#76](https://github.com/ritankarsaha/AgentReplay/issues/76) | Clarify what installing the controlplane Python extra provides | P2 | docs |

## v0.2 - Reliable replay and CI gate

Make record -> replay -> generated test -> CI gate dependable on real agents.

| Issue | Title | Priority | Area |
|---|---|---|---|
| [#112](https://github.com/ritankarsaha/AgentReplay/issues/112) | Redaction v2: free-text PII detection, redaction profiles and a verification tool | P0 | sdk, security |
| [#120](https://github.com/ritankarsaha/AgentReplay/issues/120) | Test generator: open a pull request in the user's repository with the generated test | P0 | ingest, web |
| [#14](https://github.com/ritankarsaha/AgentReplay/issues/14) | Run every active regression case in CI by paginating the case list | P1 | ci |
| [#15](https://github.com/ritankarsaha/AgentReplay/issues/15) | Set the GitHub Action verdict from structured CLI output | P1 | ci |
| [#16](https://github.com/ritankarsaha/AgentReplay/issues/16) | Post the regression report when the gate blocks a pull request | P1 | ci |
| [#19](https://github.com/ritankarsaha/AgentReplay/issues/19) | Mark regression cases without assertions as insufficient evidence | P1 | sdk, ci |
| [#20](https://github.com/ritankarsaha/AgentReplay/issues/20) | Keep evaluating the gate when a case entrypoint cannot be imported | P1 | ci |
| [#23](https://github.com/ritankarsaha/AgentReplay/issues/23) | Keep serialized span batches within the ingest byte limit | P1 | sdk |
| [#24](https://github.com/ritankarsaha/AgentReplay/issues/24) | Retry transient span export failures with bounded backoff | P1 | sdk |
| [#29](https://github.com/ritankarsaha/AgentReplay/issues/29) | Add strict request matching to deterministic replay | P1 | sdk |
| [#30](https://github.com/ritankarsaha/AgentReplay/issues/30) | Capture and replay provider streaming responses | P1 | sdk |
| [#40](https://github.com/ritankarsaha/AgentReplay/issues/40) | Dispatch classification only after the ingest transaction commits | P1 | ingest |
| [#41](https://github.com/ritankarsaha/AgentReplay/issues/41) | Recover pending classification jobs after a broker outage | P1 | ingest |
| [#48](https://github.com/ritankarsaha/AgentReplay/issues/48) | Promote a recorded failure to a regression case from its run page | P1 | web |
| [#61](https://github.com/ritankarsaha/AgentReplay/issues/61) | Add explicit run boundaries for long-lived agent processes | P1 | sdk |
| [#63](https://github.com/ritankarsaha/AgentReplay/issues/63) | Replay recorded clock and random checkpoint values | P1 | sdk |
| [#67](https://github.com/ritankarsaha/AgentReplay/issues/67) | Keep successful tool calls successful when result serialization fails | P1 | sdk |
| [#68](https://github.com/ritankarsaha/AgentReplay/issues/68) | Generate distinct fixture filenames for distinct run IDs | P1 | sdk |
| [#74](https://github.com/ritankarsaha/AgentReplay/issues/74) | Keep regression assertions active under Python optimization | P1 | sdk, security |
| [#108](https://github.com/ritankarsaha/AgentReplay/issues/108) | Capture payloads over 32 KB in object storage instead of dropping them | P1 | sdk, ingest |
| [#109](https://github.com/ritankarsaha/AgentReplay/issues/109) | Sampling controls: always keep failures, sample the rest | P1 | sdk |
| [#110](https://github.com/ritankarsaha/AgentReplay/issues/110) | Benchmark and publish SDK recording overhead (latency, memory, CPU) | P1 | sdk, testing |
| [#111](https://github.com/ritankarsaha/AgentReplay/issues/111) | Load-test the exporter to ingest path and tune batching and backpressure | P1 | sdk, ingest |
| [#113](https://github.com/ritankarsaha/AgentReplay/issues/113) | Streaming hardening: assemble chunks and record timing metadata | P1 | sdk |
| [#114](https://github.com/ritankarsaha/AgentReplay/issues/114) | Failure-detection inputs: user-feedback webhook and output-validator hook | P1 | sdk, ingest |
| [#118](https://github.com/ritankarsaha/AgentReplay/issues/118) | Replay fidelity study: dogfood deterministic replay on three messy real agents | P1 | sdk, testing |
| [#119](https://github.com/ritankarsaha/AgentReplay/issues/119) | Divergence-as-diff: show `ReplayDivergence` in the viewer and CLI | P1 | sdk, web |
| [#121](https://github.com/ritankarsaha/AgentReplay/issues/121) | Distinguish an agent regression from an infrastructure error in generated tests and the gate | P1 | sdk, ci |
| [#122](https://github.com/ritankarsaha/AgentReplay/issues/122) | Assertion specs get a lifecycle: versioning, in-viewer editing, approval and quarantine | P1 | ingest, web |
| [#123](https://github.com/ritankarsaha/AgentReplay/issues/123) | Semantic judge reliability: consistency evaluation, ensembling and calibration | P1 | sdk, testing |
| [#124](https://github.com/ritankarsaha/AgentReplay/issues/124) | Classifier hardening: client timeouts, retries and an evaluation set for the MAST taxonomy | P1 | ingest, testing |
| [#126](https://github.com/ritankarsaha/AgentReplay/issues/126) | Failure clusters dashboard grouped by MAST class | P1 | web |
| [#128](https://github.com/ritankarsaha/AgentReplay/issues/128) | Publish the `agentreplay-gate` Action to the Marketplace with a versioned `v1` tag | P1 | ci |
| [#129](https://github.com/ritankarsaha/AgentReplay/issues/129) | Public demo repository: a staged PR that turns the gate red | P1 | docs |
| [#134](https://github.com/ritankarsaha/AgentReplay/issues/134) | Data retention, project deletion and export (GDPR-style controls) | P1 | ingest, security |
| [#135](https://github.com/ritankarsaha/AgentReplay/issues/135) | Distributed rate limiting and abuse protection | P1 | ingest, security |
| [#137](https://github.com/ritankarsaha/AgentReplay/issues/137) | Threat model and security test suite for ingest and the viewer | P1 | security, testing |
| [#139](https://github.com/ritankarsaha/AgentReplay/issues/139) | Documentation site: concepts, guides, API reference and self-hosting | P1 | docs |
| [#140](https://github.com/ritankarsaha/AgentReplay/issues/140) | Examples gallery with CI-run smoke tests for every supported framework | P1 | docs, testing |
| [#141](https://github.com/ritankarsaha/AgentReplay/issues/141) | Code quality gates: ruff, type checking, prettier, coverage and pre-commit | P1 | ci |
| [#144](https://github.com/ritankarsaha/AgentReplay/issues/144) | Validate the hook-based recorder for coding-agent CLIs against a live session | P1 | sdk, testing |
| [#145](https://github.com/ritankarsaha/AgentReplay/issues/145) | Nightly live contract tests against real provider APIs (maintainer-only secrets) | P1 | ci, testing |
| [#147](https://github.com/ritankarsaha/AgentReplay/issues/147) | Cursor pagination for runs, spans, incidents and regression cases | P1 | ingest, web |
| [#17](https://github.com/ritankarsaha/AgentReplay/issues/17) | Document and support installing the agent's dependencies before the gate | P2 | ci, docs |
| [#18](https://github.com/ritankarsaha/AgentReplay/issues/18) | Reject zero and negative trial counts at the CI gate | P2 | sdk, ci |
| [#21](https://github.com/ritankarsaha/AgentReplay/issues/21) | Escape regression report table cells | P2 | ci, security |
| [#22](https://github.com/ritankarsaha/AgentReplay/issues/22) | Add opt-in baseline comparison for regression verdicts | P2 | ci |
| [#27](https://github.com/ritankarsaha/AgentReplay/issues/27) | Add offline trace validation before replay and fixture generation | P2 | sdk |
| [#28](https://github.com/ritankarsaha/AgentReplay/issues/28) | Handle invalid success responses from the trace endpoint | P2 | sdk |
| [#31](https://github.com/ritankarsaha/AgentReplay/issues/31) | Add a replay option to fail on unused recorded calls | P2 | sdk |
| [#32](https://github.com/ritankarsaha/AgentReplay/issues/32) | Preserve LangGraph span parentage across parallel async nodes | P2 | sdk |
| [#33](https://github.com/ritankarsaha/AgentReplay/issues/33) | Support recorded input for parameterized replay entrypoints | P2 | sdk |
| [#34](https://github.com/ritankarsaha/AgentReplay/issues/34) | Signal when generated pytest files have no assertions | P2 | sdk |
| [#35](https://github.com/ritankarsaha/AgentReplay/issues/35) | Provide an awaitable replay API for callers with an active event loop | P2 | sdk |
| [#36](https://github.com/ritankarsaha/AgentReplay/issues/36) | Allow explicit agent input in generated regression fixtures | P2 | sdk |
| [#38](https://github.com/ritankarsaha/AgentReplay/issues/38) | Validate uploaded regression trial counts and verdicts | P2 | ingest |
| [#39](https://github.com/ritankarsaha/AgentReplay/issues/39) | Reserve assertion-generation quota for requests that use the model | P2 | ingest |
| [#42](https://github.com/ritankarsaha/AgentReplay/issues/42) | Deduplicate concurrent classification work for the same run | P2 | ingest |
| [#46](https://github.com/ritankarsaha/AgentReplay/issues/46) | Browse historical runs and clarify what the overview counts | P2 | web |
| [#60](https://github.com/ritankarsaha/AgentReplay/issues/60) | Stop recording new spans after SDK shutdown | P2 | sdk |
| [#62](https://github.com/ritankarsaha/AgentReplay/issues/62) | Preserve outer replay state when a replay context is nested | P2 | sdk |
| [#64](https://github.com/ritankarsaha/AgentReplay/issues/64) | Preserve non-string dictionary keys in recorded tool results | P2 | sdk |
| [#65](https://github.com/ritankarsaha/AgentReplay/issues/65) | Escape ordinary dictionaries that look like typed-serialization envelopes | P2 | sdk |
| [#66](https://github.com/ritankarsaha/AgentReplay/issues/66) | Clear a cancelled async tool's active span parent | P2 | sdk |
| [#69](https://github.com/ritankarsaha/AgentReplay/issues/69) | Render and validate both generated files before writing either | P2 | sdk |
| [#70](https://github.com/ritankarsaha/AgentReplay/issues/70) | Explain provider response reconstruction failures during replay | P2 | sdk |
| [#71](https://github.com/ritankarsaha/AgentReplay/issues/71) | Order replay calls and fixtures by absolute timestamps | P2 | sdk |
| [#72](https://github.com/ritankarsaha/AgentReplay/issues/72) | Add a CLI command to save a hosted trace for offline replay | P2 | sdk |
| [#73](https://github.com/ritankarsaha/AgentReplay/issues/73) | Carry the SDK environment setting through to the recorded run | P2 | sdk |
| [#77](https://github.com/ritankarsaha/AgentReplay/issues/77) | Keep recorded run timestamps accurate when batches arrive out of order | P2 | ingest |
| [#78](https://github.com/ritankarsaha/AgentReplay/issues/78) | Keep the newest explicit failure marker across out-of-order batches | P2 | ingest |
| [#79](https://github.com/ritankarsaha/AgentReplay/issues/79) | Keep the root span and failure context in large classifier summaries | P2 | ingest |
| [#80](https://github.com/ritankarsaha/AgentReplay/issues/80) | Validate generated assertion specs for conflicting tool rules | P2 | ingest |
| [#84](https://github.com/ritankarsaha/AgentReplay/issues/84) | Make repeated uploads of the same gate result idempotent | P2 | ingest, ci |
| [#86](https://github.com/ritankarsaha/AgentReplay/issues/86) | Make regression case status transitions atomic | P2 | ingest |
| [#89](https://github.com/ritankarsaha/AgentReplay/issues/89) | Filter long run timelines by span name and type | P2 | web |
| [#91](https://github.com/ritankarsaha/AgentReplay/issues/91) | Open a valid project page when switching projects from a detail view | P2 | web |
| [#138](https://github.com/ritankarsaha/AgentReplay/issues/138) | Supply-chain hardening: pin Actions by SHA, OpenSSF Scorecard, SBOM and provenance | P2 | ci, security |
| [#146](https://github.com/ritankarsaha/AgentReplay/issues/146) | Observability for the ingest service: metrics, tracing and structured logs | P2 | ingest, infra |
| [#25](https://github.com/ritankarsaha/AgentReplay/issues/25) | Validate exporter batch size and flush interval before starting | P3 | sdk |
| [#26](https://github.com/ritankarsaha/AgentReplay/issues/26) | Show a doctor check result for network failures after health succeeds | P3 | sdk |
| [#37](https://github.com/ritankarsaha/AgentReplay/issues/37) | Support time-window output assertions that cross midnight | P3 | sdk |
| [#81](https://github.com/ritankarsaha/AgentReplay/issues/81) | Expose when a classification predates new run evidence | P3 | ingest, web |
| [#83](https://github.com/ritankarsaha/AgentReplay/issues/83) | Validate regression case priorities at creation | P3 | ingest |
| [#85](https://github.com/ritankarsaha/AgentReplay/issues/85) | Validate span duration before storing it | P3 | ingest |

## v0.3 - Multi-model and governance

Multi-model ensemble, teams/roles and the governance control plane.

| Issue | Title | Priority | Area |
|---|---|---|---|
| [#133](https://github.com/ritankarsaha/AgentReplay/issues/133) | Organisations, teams and role-based access for projects | P1 | ingest, web |
| [#150](https://github.com/ritankarsaha/AgentReplay/issues/150) | Control plane: recompute the trust score server-side on run completion and regression results | P1 | ingest, controlplane |
| [#43](https://github.com/ritankarsaha/AgentReplay/issues/43) | Make production incident capture idempotent across client retries | P2 | ingest, controlplane |
| [#52](https://github.com/ritankarsaha/AgentReplay/issues/52) | Avoid folding different incident experiments into one scoreboard row | P2 | controlplane |
| [#115](https://github.com/ritankarsaha/AgentReplay/issues/115) | Framework adapters: LlamaIndex, Pydantic AI and AutoGen | P2 | sdk |
| [#116](https://github.com/ritankarsaha/AgentReplay/issues/116) | Provider patching: Google GenAI, AWS Bedrock, Mistral and Cohere clients | P2 | sdk |
| [#117](https://github.com/ritankarsaha/AgentReplay/issues/117) | Windows support for the SDK and CLI | P2 | sdk |
| [#125](https://github.com/ritankarsaha/AgentReplay/issues/125) | Unify classifier, assertion and judge model backends behind one provider interface | P2 | sdk, ingest |
| [#127](https://github.com/ritankarsaha/AgentReplay/issues/127) | Run comparison: diff two runs side by side | P2 | web |
| [#130](https://github.com/ritankarsaha/AgentReplay/issues/130) | Ensemble CI gate: flag cases that pass on the current model but diverge on others as fragile | P2 | ci |
| [#131](https://github.com/ritankarsaha/AgentReplay/issues/131) | Viewer: minority-report diff of each model's output on an LLM span | P2 | web |
| [#132](https://github.com/ritankarsaha/AgentReplay/issues/132) | Publish measured per-model accuracy before claiming routing recommendations | P2 | docs, testing |
| [#136](https://github.com/ritankarsaha/AgentReplay/issues/136) | API key management: scopes, expiry, last-used and an audit log | P2 | ingest, web, security |
| [#149](https://github.com/ritankarsaha/AgentReplay/issues/149) | Accessibility audit of the viewer (WCAG 2.2 AA) | P2 | web |
| [#151](https://github.com/ritankarsaha/AgentReplay/issues/151) | Control plane: alert delivery channels (webhook, Slack, email) with retries | P2 | controlplane |
| [#45](https://github.com/ritankarsaha/AgentReplay/issues/45) | Report usage budget figures with their coverage | P3 | ingest, web |
| [#47](https://github.com/ritankarsaha/AgentReplay/issues/47) | Filter incidents by status and agent | P3 | web, controlplane |
| [#49](https://github.com/ritankarsaha/AgentReplay/issues/49) | Make Replay restart walkthrough playback on the first click | P3 | web, controlplane |
| [#50](https://github.com/ritankarsaha/AgentReplay/issues/50) | Label the Generate Test entrypoint and announce request status | P3 | web |
| [#51](https://github.com/ritankarsaha/AgentReplay/issues/51) | Show feedback when copying from the dashboard fails | P3 | web |
| [#53](https://github.com/ritankarsaha/AgentReplay/issues/53) | Discard invalid SAM box geometry before rendering overlays | P3 | controlplane |
| [#54](https://github.com/ritankarsaha/AgentReplay/issues/54) | Isolate cassette responses from caller mutations | P3 | controlplane |
| [#55](https://github.com/ritankarsaha/AgentReplay/issues/55) | Validate cassette versions and write recordings atomically | P3 | controlplane |
| [#56](https://github.com/ritankarsaha/AgentReplay/issues/56) | Reject nonpositive rehearsal run counts | P3 | controlplane |
| [#57](https://github.com/ritankarsaha/AgentReplay/issues/57) | Clean up local ingest databases and subprocesses after rehearsals | P3 | controlplane |
| [#58](https://github.com/ritankarsaha/AgentReplay/issues/58) | Validate the credit audit budget before computing percentages | P3 | controlplane |
| [#87](https://github.com/ritankarsaha/AgentReplay/issues/87) | Include control-plane spans in the run summary breakdown | P3 | web, controlplane |
| [#88](https://github.com/ritankarsaha/AgentReplay/issues/88) | Show an accurate open-incident count in the banner | P3 | web, controlplane |
| [#90](https://github.com/ritankarsaha/AgentReplay/issues/90) | Make the trust history chart show when scores changed | P3 | web, controlplane |
| [#92](https://github.com/ritankarsaha/AgentReplay/issues/92) | Show a walkthrough fallback when screenshot evidence is unavailable | P3 | web, controlplane |
| [#93](https://github.com/ritankarsaha/AgentReplay/issues/93) | Keep end-of-run waterfall markers inside the timeline | P3 | web |
| [#94](https://github.com/ritankarsaha/AgentReplay/issues/94) | Distinguish valid declines from missed bookings in the model scoreboard | P3 | controlplane |
| [#95](https://github.com/ritankarsaha/AgentReplay/issues/95) | Use cassette fallback when the live chooser returns malformed output | P3 | controlplane |
| [#96](https://github.com/ritankarsaha/AgentReplay/issues/96) | Link decision contradictions to the documents that informed them | P3 | controlplane |
| [#97](https://github.com/ritankarsaha/AgentReplay/issues/97) | Avoid charging the credit ledger for an already-classified incident | P3 | controlplane |
| [#98](https://github.com/ritankarsaha/AgentReplay/issues/98) | Add explicit lifecycle management for the control-plane HTTP client | P3 | controlplane |
| [#99](https://github.com/ritankarsaha/AgentReplay/issues/99) | Show benchmark accuracy alongside successful and attempted trial counts | P3 | web, controlplane |
| [#148](https://github.com/ritankarsaha/AgentReplay/issues/148) | Hourly dashboard: model daylight-saving transitions inside multi-day windows | P3 | web |

## v1.0 - Production scale

Scale, enterprise needs and the long-term roadmap.

| Issue | Title | Priority | Area |
|---|---|---|---|
| [#154](https://github.com/ritankarsaha/AgentReplay/issues/154) | Auto-remediation v0: propose a prompt/config patch and open a PR with the regression test | P2 | ingest |
| [#156](https://github.com/ritankarsaha/AgentReplay/issues/156) | Multi-agent replay: whole-crew replay now, partial replay later | P2 | sdk |
| [#152](https://github.com/ritankarsaha/AgentReplay/issues/152) | Control plane: pluggable connector interface for the access-token broker | P3 | controlplane |
| [#153](https://github.com/ritankarsaha/AgentReplay/issues/153) | Control plane: optional advisory detector for in-scope but suspicious behaviour | P3 | controlplane |
| [#155](https://github.com/ritankarsaha/AgentReplay/issues/155) | TypeScript SDK (recorder first) | P3 | sdk |
| [#157](https://github.com/ritankarsaha/AgentReplay/issues/157) | Tool sandbox mode for replay: run tools against a user-provided sandbox | P3 | sdk |
| [#158](https://github.com/ritankarsaha/AgentReplay/issues/158) | Plan limits and usage metering (free tier quotas) with billing integration | P3 | ingest, web |
| [#159](https://github.com/ritankarsaha/AgentReplay/issues/159) | SSO (SAML/OIDC) and an enterprise self-host guide | P3 | web, security |

