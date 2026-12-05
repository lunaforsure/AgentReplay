from __future__ import annotations

import copy
import json
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

import agentreplay
from agentreplay import ConfigurationError, cli
from agentreplay.fingerprint import compute_fingerprint
from agentreplay.redaction import (
    DEFAULT_PII_FIELD_NAMES,
    REDACTED_VALUE,
    CustomRule,
    Redactor,
    RunTokenizer,
    create_redactor,
    redact_fields,
    redact_pii,
    scan_payload,
    scan_trace,
)
from agentreplay.replay import replay_mode
from agentreplay.replay.exceptions import TraceFetchError


def _make_luhn_card(prefix: str = "453201511283036") -> str:
    digits = [int(d) for d in prefix]
    total = 0
    for idx, n in enumerate(reversed(digits)):
        val = n * 2 if idx % 2 == 0 else n
        if val > 9:
            val -= 9
        total += val
    check = (10 - (total % 10)) % 10
    return prefix + str(check)


def _make_iban(country: str, bban: str) -> str:
    rearranged = (bban + country + "00").upper()
    numeric = "".join(str(ord(c) - 55) if c.isalpha() else c for c in rearranged)
    check = 98 - (int(numeric) % 97)
    return f"{country.upper()}{check:02d}{bban.upper()}"


def _make_fake_jwt(trailing_hyphen: bool = False) -> str:
    # Assembled dynamically so secret scanners never flag static test fixtures.
    header = "eyJ" + "hbGciOiJIUzI1NiJ9"
    body = "eyJ" + "zdWIiOiJ1c2VyXzEyMyJ9"
    sig = "c2lnbmF0dXJlX3ZhbHVl" + ("-" if trailing_hyphen else "X")
    return ".".join((header, body, sig))


def _make_fake_keys() -> dict:
    # Synthetic shapes built at runtime to stay clean under gitleaks history scans.
    return {
        "openai": "sk" + "-proj-" + "a1b2c3d4e5f6g7h8i9j0",
        "stripe": "sk" + "_live_" + "1234567890abcdef1234",
        "github": "ghp" + "_" + "a1b2c3d4e5" * 3,
        "github_pat": "github" + "_pat_" + "11abcdefg01234567890abcd",
        "gitlab": "glpat" + "-" + "abcdefghijklmnopqrst12",
        "slack": "xoxb" + "-" + "1234567890-abcdef123456",
        "aws": "AKIA" + "0123456789ABCDEF",
        "google": "AIza" + "SyA1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q",
        "hf": "hf" + "_" + "AbCdEfGhIjKlMnOpQrStUvWx",
        "npm": "npm" + "_" + "1234567890abcdefghij12",
        "sendgrid": "SG" + "." + "abcdefghijklmnop12" + "." + "1234567890abcdefgh",
        "agentreplay": "ar" + "_" + "1234567890abcdef1234",
        "bearer": "tok_9f8e7d6c5b4a3210fedcba",
        "pem": (
            "-----BEGIN " + "RSA PRIVATE KEY-----\n"
            + "MIIBOgIBAAJBALeFakeKeyMaterialOnlyForUnitTest==\n"
            + "-----END " + "RSA PRIVATE KEY-----"
        ),
    }


def test_redact_pii_masks_default_fields_case_insensitive():
    payload = {
        "Email": "alice@example.com",
        "password": "hunter2",
        "model": "gpt-4o-mini",
    }

    redacted = redact_pii(payload)

    assert redacted["Email"] == REDACTED_VALUE
    assert redacted["password"] == REDACTED_VALUE
    assert redacted["model"] == "gpt-4o-mini"


def test_redact_pii_is_recursive_through_dicts_and_lists():
    payload = {
        "messages": [
            {"role": "user", "content": "hi", "metadata": {"email": "bob@example.com"}},
            {"role": "assistant", "content": "hello"},
        ]
    }

    redacted = redact_pii(payload)

    assert redacted["messages"][0]["metadata"]["email"] == REDACTED_VALUE
    assert redacted["messages"][0]["content"] == "hi"
    assert redacted["messages"][1]["content"] == "hello"


def test_redact_pii_does_not_mutate_input():
    payload = {"email": "alice@example.com", "nested": [{"text": "call +1-415-555-0199"}]}
    snapshot = copy.deepcopy(payload)
    redact_pii(payload)
    assert payload == snapshot


def test_redact_fields_custom_field_names_and_replacement():
    custom = redact_fields(["custom_secret"], replacement="***")
    payload = {"custom_secret": "shh", "email": "alice@example.com"}

    redacted = custom(payload)

    assert redacted["custom_secret"] == "***"
    assert redacted["email"] == "alice@example.com"


def test_default_pii_field_names_cover_common_secrets():
    for name in ("email", "password", "api_key", "ssn", "credit_card", "iban", "jwt"):
        assert name in DEFAULT_PII_FIELD_NAMES


def test_standard_profile_redacts_all_builtin_detectors_in_nested_payloads():
    valid_card = _make_luhn_card()
    spaced_card = " ".join(valid_card[i : i + 4] for i in range(0, 16, 4))
    invalid_card = valid_card[:-1] + str((int(valid_card[-1]) + 1) % 10)
    jwt = _make_fake_jwt(trailing_hyphen=True)
    keys = _make_fake_keys()
    de_iban = "DE89 3704 0044 0532 0130 00"
    bad_iban = "DE00 3704 0044 0532 0130 00"

    payload = {
        "messages": [
            {
                "role": "user",
                "content": (
                    f"Contact mailto:alice@example.com, +1-415-555-0199, "
                    f"+44 20 7946 0958, +91 98765 43210, or (415) 555-0142. "
                    f"Card: {spaced_card} and invalid {invalid_card}. "
                    f"IBAN: {de_iban} OK and invalid {bad_iban}. "
                    f"JWT: {jwt} end."
                ),
            }
        ],
        "tool_output": {
            "keys": tuple(f"val={v}" for k, v in keys.items() if k != "bearer"),
            "auth": f"Bearer {keys['bearer']}",
        },
    }

    redacted = redact_pii(payload)
    text = redacted["messages"][0]["content"]

    assert "alice@example.com" not in text
    assert "415-555-0199" not in text
    assert "7946 0958" not in text
    assert "98765 43210" not in text
    assert "555-0142" not in text
    assert spaced_card not in text
    assert f"Card: {REDACTED_VALUE} and" in text  # trailing space preserved
    assert invalid_card in text
    assert de_iban not in text
    assert f"IBAN: {REDACTED_VALUE} OK" in text  # trailing uppercase word preserved
    assert bad_iban in text
    assert jwt not in text
    assert f"JWT: {REDACTED_VALUE} end." in text  # trailing '-' boundary handled

    assert isinstance(redacted["tool_output"]["keys"], tuple)
    for k, v in keys.items():
        if k == "bearer":
            continue
        assert all(v not in item for item in redacted["tool_output"]["keys"]), f"missed {k}"
    assert redacted["tool_output"]["auth"] == f"Bearer {REDACTED_VALUE}"
    assert scan_payload(redacted, profile="standard") == []


def test_false_positive_guards():
    valid_card = _make_luhn_card()
    benign = {
        "date": "2026-12-05",
        "timestamp": "2026-12-05T03:15:00+00:00",
        "version": "1.2.3.4",
        "order_id": "ORD-415-555-0199",
        "zeros": "0000000000000000",
        "mixed_sep": f"{valid_card[:4]}-{valid_card[4:8]} {valid_card[8:12]}-{valid_card[12:]}",
        "hex_hash": f"deadbeef{valid_card}cafe",
        "prose": "The bearer responsibilities are documented in section 4.",
        "multiline": "415-555\n0199",
        "usage": {"max_tokens": 1024, "input_tokens": 200, "output_tokens": 50},
    }

    assert redact_pii(benign) == benign
    assert scan_payload(benign, profile="standard") == []


def test_bearer_jwt_deduplicated_as_single_jwt_finding():
    jwt = _make_fake_jwt()
    findings = scan_payload({"header": f"Bearer {jwt}"}, profile="standard")
    assert len(findings) == 1
    assert findings[0].detector == "jwt"


def test_profiles_off_standard_strict_and_compound_keys():
    payload = {
        "text": (
            "SSN 123-45-6789 invalid 000-12-3456 IP 10.0.0.1 "
            "not-ip 1.2.3.4.5 email a@b.com"
        ),
        "user_email": "hidden-value",
        "openaiApiKey": "raw-secret",
        "max_tokens": 2048,
        "input_tokens": 128,
        "output_tokens": 64,
    }

    off_redactor = create_redactor(profile="off")
    assert off_redactor(payload) == payload

    std_out = create_redactor(profile="standard")(payload)
    assert "a@b.com" not in std_out["text"]
    assert "123-45-6789" in std_out["text"]
    assert "10.0.0.1" in std_out["text"]
    assert std_out["user_email"] == "hidden-value"
    assert std_out["max_tokens"] == 2048

    strict_out = create_redactor(profile="strict")(payload)
    assert "a@b.com" not in strict_out["text"]
    assert "123-45-6789" not in strict_out["text"]
    assert "000-12-3456" in strict_out["text"]  # invalid SSA area rejected
    assert "10.0.0.1" not in strict_out["text"]
    assert "1.2.3.4.5" in strict_out["text"]
    assert strict_out["user_email"] == REDACTED_VALUE
    assert strict_out["openaiApiKey"] == REDACTED_VALUE
    assert strict_out["max_tokens"] == 2048
    assert strict_out["input_tokens"] == 128
    assert strict_out["output_tokens"] == 64
    assert scan_payload(strict_out, profile="strict") == []


def test_invalid_profile_raises():
    with pytest.raises(ValueError):
        create_redactor(profile="paranoid")
    with pytest.raises(ValueError):
        scan_payload({"a": "b"}, profile="paranoid")
    with pytest.raises(ConfigurationError):
        agentreplay.init(enabled=False, redact="paranoid")


def test_init_accepts_profile_string_and_exports():
    cfg = agentreplay.init(enabled=False, redact="strict")
    assert isinstance(cfg.redact, Redactor)
    assert cfg.redact.profile == "strict"
    assert hasattr(agentreplay, "create_redactor")
    assert hasattr(agentreplay, "scan_trace")


def test_custom_regex_and_callable_rules_with_tokenization_and_scan():
    redactor = create_redactor(
        profile="off",
        custom_rules=[
            CustomRule("ticket", re.compile(r"PROJ-\d+"), replacement="[TICKET]"),
            CustomRule("code", r"CODE-[A-Z]{3}", replacement="[CODE]"),
            CustomRule("upper", lambda s: s.replace("SECRET", "[HIDDEN]")),
            re.compile(r"ACC#\d{4}"),
        ],
    )
    out = redactor({"msg": "See PROJ-42, CODE-XYZ, ACC#9999 for SECRET"})
    assert out["msg"] == f"See [TICKET], [CODE], {REDACTED_VALUE} for [HIDDEN]"

    tok_redactor = create_redactor(
        profile="off",
        tokenize=True,
        salt="s",
        custom_rules=[CustomRule("ticket", r"PROJ-\d+")],
    )
    raw = {"msg": "See PROJ-42 and PROJ-42"}
    tokenized = tok_redactor(raw)
    assert "PROJ-42" not in tokenized["msg"]
    assert "<TOK:custom:ticket:" in tokenized["msg"]
    assert tok_redactor.detokenize(tokenized) == raw

    findings = scan_payload(raw, profile="off", custom_rules=[CustomRule("ticket", r"PROJ-\d+")])
    assert len(findings) == 2
    assert findings[0].detector == "custom:ticket"


def test_deterministic_reversible_tokenization_salt_thread_safety_and_repr():
    redactor = create_redactor(profile="standard", tokenize=True, salt="run-123")
    other_salt = create_redactor(profile="standard", tokenize=True, salt="run-999")

    p_alice_1 = {"prompt": "Email alice@example.com twice: alice@example.com"}
    p_alice_2 = {"prompt": "Email alice@example.com twice: alice@example.com"}
    p_bob = {"prompt": "Email bob@example.com twice: bob@example.com"}

    r1 = redactor(p_alice_1)
    r2 = redactor(p_alice_2)
    r_bob = redactor(p_bob)
    r_other = other_salt(p_alice_1)

    assert compute_fingerprint(r1) == compute_fingerprint(r2)
    assert compute_fingerprint(r1) != compute_fingerprint(r_bob)
    assert r1 != r_other
    assert "alice@example.com" not in r1["prompt"]
    assert "<TOK:email:" in r1["prompt"]
    assert redactor.detokenize(r1) == p_alice_1
    assert redactor(r1) == r1  # idempotent on already-tokenized payloads

    # Never expose raw secrets or salt in repr().
    assert "alice@example.com" not in repr(redactor.tokenizer)
    assert "run-123" not in repr(redactor.tokenizer)

    # Single-pass detokenize resists values containing other tokens.
    tok = RunTokenizer(salt="safe")
    t1 = tok.tokenize("email", "a@example.com")
    t2 = tok.tokenize("field:note", f"literal {t1}")
    assert tok.detokenize_text(t2) == f"literal {t1}"

    # Concurrent tokenization returns identical tokens for identical inputs.
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: tok.tokenize("email", "concurrent@example.com"), range(64)))
    assert len(set(results)) == 1

    # Non-tokenizing redactor rejects detokenize().
    with pytest.raises(ValueError):
        create_redactor(profile="standard").detokenize({"a": "b"})


def test_tool_recording_and_replay_fidelity_with_redaction():
    live_calls = []

    @agentreplay.tool(name="lookup_customer")
    def lookup_customer(message: str) -> dict:
        live_calls.append(message)
        return {"reply": f"Handled {message}", "email": "support@example.com"}

    # Baseline unredacted fingerprint
    agentreplay.init(api_key="test-key", project_id="proj")
    lookup_customer("Help alice@example.com")
    unredacted_fp = agentreplay.get_recorded_spans()[0].fingerprint
    agentreplay.shutdown()

    # Record with deterministic tokenization enabled
    from agentreplay.collector import get_collector

    get_collector().clear()
    redactor = create_redactor(profile="standard", tokenize=True, salt="run-salt")
    agentreplay.init(api_key="test-key", project_id="proj", redact=redactor)
    out_a1 = lookup_customer("Help alice@example.com")
    out_b = lookup_customer("Help bob@example.com")
    out_a2 = lookup_customer("Help alice@example.com")
    spans = list(agentreplay.get_recorded_spans())
    agentreplay.shutdown()

    assert len(spans) == 3
    # Pre-redaction fingerprint matches unredacted recording exactly.
    assert spans[0].fingerprint == unredacted_fp
    assert spans[0].fingerprint == spans[2].fingerprint
    assert spans[0].fingerprint != spans[1].fingerprint

    # Post-redaction tokenized fingerprints stay stable and distinct.
    assert compute_fingerprint(spans[0].input) == compute_fingerprint(spans[2].input)
    assert compute_fingerprint(spans[0].input) != compute_fingerprint(spans[1].input)

    # Zero residual PII in exported span dicts.
    exported = {"spans": [s.to_dict() for s in spans]}
    assert scan_trace(exported, profile="standard") == []

    # Detokenize recovers original tool output within the run.
    assert redactor.detokenize(spans[0].output) == out_a1
    assert redactor.detokenize(spans[1].output) == out_b
    assert redactor.detokenize(spans[2].output) == out_a2

    # Replay serves recorded spans without ever invoking the real tool body.
    live_calls.clear()
    with replay_mode(exported["spans"]) as session:
        replayed_a1 = lookup_customer("Help alice@example.com")
        replayed_b = lookup_customer("Help bob@example.com")
        replayed_a2 = lookup_customer("Help alice@example.com")
        assert session.remaining_count() == 0
    assert live_calls == []
    assert redactor.detokenize(replayed_a1) == out_a1
    assert redactor.detokenize(replayed_b) == out_b
    assert redactor.detokenize(replayed_a2) == out_a2


def test_scan_trace_uses_id_skips_metadata_and_checks_sensitive_fields():
    trace = {
        "spans": [
            {
                "id": "sp-123",
                "run_id": "run-1",
                "started_at": "2026-12-05T03:00:00+00:00",
                "fingerprint": "4532015112830366" * 4,
                "input": {
                    "password": "my-secret-password",
                    "address": {"street": "123 Main St"},
                    "email": REDACTED_VALUE,
                    "empty": "",
                    "none_field": None,
                },
                "output": {"ok": True},
            }
        ]
    }
    findings = scan_trace(trace, profile="standard")
    detectors = {(f.span_id, f.detector, f.path) for f in findings}
    assert ("sp-123", "field:password", "$.input.password") in detectors
    assert ("sp-123", "field:address", "$.input.address") in detectors
    assert all("my-secret-password" not in f.preview for f in findings)
    assert len(findings) == 2


def test_cli_redact_check_local_file_flags_and_json(tmp_path: Path, capsys):
    dirty_file = tmp_path / "dirty.json"
    dirty_file.write_text(
        json.dumps({"spans": [{"id": "s1", "input": {"msg": "hi alice@example.com"}}]})
    )
    assert cli.main(["redact-check", str(dirty_file)]) == 1
    out = capsys.readouterr().out
    assert "[email]" in out
    assert "span=s1" in out
    assert "alice@example.com" not in out  # preview must stay masked

    assert cli.main(["redact-check", "--file", str(dirty_file), "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["profile"] == "standard"
    assert payload["count"] == 1
    assert payload["findings"][0]["span_id"] == "s1"
    assert payload["findings"][0]["detector"] == "email"

    clean_file = tmp_path / "clean.json"
    clean_file.write_text(
        json.dumps({"spans": [{"id": "s1", "input": {"msg": f"hi {REDACTED_VALUE}"}}]})
    )
    assert cli.main(["redact-check", str(clean_file)]) == 0
    assert "0 residual findings" in capsys.readouterr().out

    strict_file = tmp_path / "strict.json"
    strict_file.write_text(
        json.dumps({"spans": [{"id": "s2", "input": {"msg": "ip 192.168.1.10"}}]})
    )
    assert cli.main(["redact-check", str(strict_file), "--profile", "standard"]) == 0
    capsys.readouterr()
    assert cli.main(["redact-check", str(strict_file), "--profile", "strict"]) == 1
    assert "[ipv4]" in capsys.readouterr().out


def test_cli_redact_check_remote_and_errors(monkeypatch, tmp_path: Path, capsys):
    monkeypatch.delenv("AGENTREPLAY_API_KEY", raising=False)

    # Missing arguments / conflicting arguments
    assert cli.main(["redact-check"]) == 1
    assert "error:" in capsys.readouterr().err
    assert cli.main(["redact-check", "run-1", "--file", "trace.json"]) == 1
    assert "error:" in capsys.readouterr().err

    # Missing .json path should report file read error, not missing API key
    missing = tmp_path / "does_not_exist.json"
    assert cli.main(["redact-check", str(missing)]) == 1
    assert "could not read trace file" in capsys.readouterr().err

    # Remote run_id without API key
    assert cli.main(["redact-check", "run-abc-123"]) == 1
    assert "no API key" in capsys.readouterr().err

    # Remote run_id with API key
    monkeypatch.setattr(
        cli,
        "fetch_run",
        lambda run_id, *, endpoint, api_key, timeout: {
            "id": run_id,
            "spans": [{"id": "sp-9", "input": {"msg": "ok"}}],
        },
    )
    assert cli.main(["redact-check", "run-abc-123", "--api-key", "k"]) == 0
    assert "0 residual findings" in capsys.readouterr().out

    # Remote fetch error
    def _fail(*args, **kwargs):
        raise TraceFetchError("run-abc-123", "404 not found")

    monkeypatch.setattr(cli, "fetch_run", _fail)
    assert cli.main(["redact-check", "run-abc-123", "--api-key", "k"]) == 1
    assert "error:" in capsys.readouterr().err


def test_property_fuzz_seeded_pii_idempotence_and_roundtrip():
    rng = random.Random(2026)
    alphabet = "abcdefghijklmnopqrstuvwxyz0123456789"
    for i in range(100):
        email = f"user{i}_{rng.randint(100, 9999)}@mail{rng.randint(1, 50)}.example.com"
        prefix_len = rng.choice([12, 14, 15, 18])
        prefix = "4" + "".join(str(rng.randint(0, 9)) for _ in range(prefix_len - 1))
        card = _make_luhn_card(prefix)
        sep = rng.choice(["", " ", "-"])
        formatted_card = sep.join(card[j : j + 4] for j in range(0, len(card), 4)) if sep else card
        bban = "".join(str(rng.randint(0, 9)) for _ in range(18))
        iban = _make_iban("DE", bban)
        phone = f"+1-{rng.randint(200, 999)}-{rng.randint(200, 999)}-{rng.randint(1000, 9999)}"
        api_key = "sk" + "-test-" + "".join(rng.choice(alphabet) for _ in range(20))
        jwt = _make_fake_jwt(trailing_hyphen=(i % 2 == 0))
        noise = f"step={i} status=ok date=2026-12-05 ver=1.2.3"

        payload = {
            "nested": [
                {"prompt": f"{noise} send to {email} phone {phone} card {formatted_card}."},
                {"bank": f"wire {iban} DONE", "auth": f"Bearer {jwt}"},
                {"tool": {"arg": api_key, "password": f"pw_{i}_secret"}},
            ]
        }
        snapshot = copy.deepcopy(payload)

        redacted = redact_pii(payload)
        assert payload == snapshot
        assert scan_payload(redacted, profile="standard") == []
        assert redact_pii(redacted) == redacted

        tok_redactor = create_redactor(profile="standard", tokenize=True, salt=f"run-{i}")
        tokenized = tok_redactor(payload)
        assert scan_payload(tokenized, profile="standard") == []
        assert tok_redactor(tokenized) == tokenized
        assert tok_redactor.detokenize(tokenized) == payload


def test_adversarial_long_inputs_linear_time():
    inputs = [
        "a" * 20_000,
        "a." * 5_000 + "@invalid",
        "1." * 5_000,
        "-" * 20_000,
        "Bearer " + "a" * 20_000,
        "-----BEGIN " + "PRIVATE KEY-----" + "A" * 20_000,
        "DE89 " + "1234 " * 2_000,
    ]
    start = time.perf_counter()
    for text in inputs:
        redact_pii({"text": text})
    elapsed = time.perf_counter() - start
    assert elapsed < 2.0, f"redaction took too long on adversarial input: {elapsed:.2f}s"
