"""Redaction v2: field-name + free-text PII/secret detection, profiles, and tokenization.

Coordinate disclosure of any redaction bypass via ``SECURITY.md`` rather than a
public issue.

Known false-positive / false-negative limits
--------------------------------------------
All built-in detectors use deterministic pattern matching plus checksum validation
(no external NLP/ML dependencies), which trades recall on obfuscated prose for
low latency, predictability, and zero runtime bloat:

- **email**: Matches standard ``local@domain.tld`` addresses (TLD 2-63 ASCII letters).
  *False negatives*: obfuscated addresses (``alice [at] example [dot] com``) or
  non-ASCII internationalized domain names.
  *False positives*: non-personal addresses such as ``noreply@example.com`` or
  RFC 5322 message IDs shaped like emails.
- **phone**: Matches ``+``-prefixed E.164 / international numbers (8-15 digits) and
  North American 10-digit numbers with separators or parentheses.
  *False negatives*: bare local numbers without separators or country code, and
  extensions (e.g. ``x123``) are left behind.
  *False positives*: hyphenated numeric identifiers formatted like ``XXX-XXX-XXXX``.
- **credit_card**: Matches 13-19 digit sequences (with optional consistent space or
  hyphen separators) and validates with the Luhn checksum (excluding all-zero runs).
  *False negatives*: card numbers with mixed separators or embedded line breaks.
  *False positives*: non-card identifiers that happen to pass Luhn (e.g. certain
  IMEI, NPI, or tracking numbers).
- **api_key**: Matches well-known vendor prefixes (``sk-``, ``sk_live_``/``sk_test_``,
  ``pk_live_``/``pk_test_``, ``rk_live_``/``rk_test_``, ``gh[pousr]_``,
  ``github_pat_``, ``glpat-``, ``xox[baprs]-``, ``AKIA``/``ASIA``, ``AIza``,
  ``hf_``, ``npm_``, ``SG.``, ``ar_``), ``Bearer <token>`` (requiring at least one
  digit or token punctuation character), and PEM private-key blocks.
  *False negatives*: unprefixed or proprietary high-entropy keys without a
  recognized prefix or ``Bearer`` header.
  *False positives*: synthetic placeholder keys matching the same prefix and length.
- **jwt**: Matches three-part base64url ``eyJ...`` JWTs.
  *False negatives*: encrypted JWEs (5 parts) or non-JSON-header tokens.
  *False positives*: synthetic example JWTs with valid base64url structure.
- **iban**: Matches uppercase ISO 13616 IBANs (using per-country lengths where
  defined) and validates with the ISO 7064 mod-97 checksum.
  *False negatives*: lowercase IBANs or truncated/malformed account numbers.
  *False positives*: negligible due to the mod-97 check.
- **ssn** (``strict`` profile only): Matches ``XXX-XX-XXXX`` excluding invalid SSA
  area/group/serial numbers (``000``, ``666``, ``9xx``, ``00``, ``0000``).
  *False negatives*: bare 9-digit SSNs without hyphens.
  *False positives*: order or part codes matching the same dashed shape.
- **ipv4** (``strict`` profile only): Matches dotted-quad IPv4 addresses.
  *False negatives*: IPv6 addresses.
  *False positives*: four-part software versions (e.g. ``1.2.3.4``).
"""

from __future__ import annotations

import hashlib
import hmac
import re
import threading
from dataclasses import dataclass
from typing import Any, Callable, Dict, FrozenSet, Iterable, List, Optional, Pattern, Sequence, Tuple, Union

from .config import RedactFn

DEFAULT_PII_FIELD_NAMES: FrozenSet[str] = frozenset(
    {
        "email",
        "e-mail",
        "phone",
        "phone_number",
        "ssn",
        "social_security_number",
        "password",
        "passwd",
        "secret",
        "client_secret",
        "api_key",
        "apikey",
        "private_key",
        "access_token",
        "refresh_token",
        "auth_token",
        "bearer_token",
        "authorization",
        "jwt",
        "credit_card",
        "card_number",
        "cvv",
        "iban",
        "address",
        "dob",
        "date_of_birth",
    }
)

# Used by the `strict` profile to catch compound field names such as `user_email`,
# `openaiApiKey`, or `billing_address` without touching LLM usage counters like
# `max_tokens` / `input_tokens` / `output_tokens` (plural `tokens` is excluded).
_STRICT_FIELD_SINGLE_TOKENS: FrozenSet[str] = frozenset(
    {
        "email",
        "phone",
        "ssn",
        "password",
        "passwd",
        "passphrase",
        "secret",
        "apikey",
        "token",
        "authorization",
        "bearer",
        "cookie",
        "credential",
        "jwt",
        "cvv",
        "iban",
        "address",
        "dob",
    }
)

_STRICT_FIELD_TOKEN_PAIRS: FrozenSet[Tuple[str, str]] = frozenset(
    {
        ("api", "key"),
        ("private", "key"),
        ("credit", "card"),
        ("card", "number"),
        ("bank", "account"),
        ("social", "security"),
        ("e", "mail"),
    }
)

_CAMEL_BOUNDARY_RE = re.compile(r"([a-z0-9])([A-Z])")
_KEY_SPLIT_RE = re.compile(r"[^a-z0-9]+")

REDACTED_VALUE = "[REDACTED]"

VALID_PROFILES: FrozenSet[str] = frozenset({"off", "standard", "strict"})

_TOKEN_RE = re.compile(r"<TOK:[A-Za-z0-9_.:-]+:[0-9a-f]{12}(?:_\d+)?>")
_TOKEN_EXACT_RE = re.compile(r"^<TOK:[A-Za-z0-9_.:-]+:[0-9a-f]{12}(?:_\d+)?>$")

# Official ISO 13616 IBAN lengths by two-letter country code. Using exact lengths
# prevents greedy matching from swallowing trailing uppercase words (e.g.
# `"DE89 3704 0044 0532 0130 00 OK"`).
_IBAN_LENGTHS: Dict[str, int] = {
    "AD": 24, "AE": 23, "AL": 28, "AT": 20, "AZ": 28, "BA": 20, "BE": 16, "BG": 22,
    "BH": 22, "BI": 27, "BR": 29, "BY": 28, "CH": 21, "CR": 22, "CY": 28, "CZ": 24,
    "DE": 22, "DJ": 27, "DK": 18, "DO": 28, "EE": 20, "EG": 29, "ES": 24, "FI": 18,
    "FK": 18, "FO": 18, "FR": 27, "GB": 22, "GE": 22, "GI": 23, "GL": 18, "GR": 27,
    "GT": 28, "HR": 21, "HU": 28, "IE": 22, "IL": 23, "IQ": 23, "IS": 26, "IT": 27,
    "JO": 30, "KW": 30, "KZ": 20, "LB": 28, "LC": 32, "LI": 21, "LT": 20, "LU": 20,
    "LV": 21, "LY": 25, "MC": 27, "MD": 24, "ME": 22, "MK": 19, "MN": 20, "MR": 27,
    "MT": 31, "MU": 30, "NI": 28, "NL": 18, "NO": 15, "OM": 23, "PK": 24, "PL": 28,
    "PS": 29, "PT": 25, "QA": 29, "RO": 24, "RS": 22, "RU": 33, "SA": 24, "SC": 31,
    "SD": 18, "SE": 24, "SI": 19, "SK": 24, "SM": 27, "SO": 23, "ST": 25, "SV": 28,
    "TL": 23, "TN": 24, "TR": 26, "UA": 29, "VA": 22, "VG": 24, "XK": 20, "YE": 30,
}

# Span metadata fields excluded by default when scanning a full span dict so UUIDs,
# timestamps, and SHA-256 fingerprints are never treated as user data.
_SPAN_METADATA_KEYS: FrozenSet[str] = frozenset(
    {"id", "span_id", "run_id", "parent_id", "type", "name", "started_at", "duration_ms", "fingerprint"}
)


def _luhn_valid(digits: str) -> bool:
    if not digits.isdigit() or not (13 <= len(digits) <= 19):
        return False
    if set(digits) == {"0"}:
        return False
    total = 0
    for idx, ch in enumerate(reversed(digits)):
        n = int(ch)
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def _card_valid(raw: str) -> bool:
    # Disallow mixed spaces and hyphens to avoid gluing adjacent numeric fields.
    if " " in raw and "-" in raw:
        return False
    return _luhn_valid(raw.replace(" ", "").replace("-", ""))


def _iban_valid(raw: str) -> bool:
    cleaned = raw.replace(" ", "").replace("-", "").upper()
    if not (15 <= len(cleaned) <= 34):
        return False
    expected_len = _IBAN_LENGTHS.get(cleaned[:2])
    if expected_len is not None and len(cleaned) != expected_len:
        return False
    if not (cleaned[:2].isalpha() and cleaned[2:4].isdigit() and cleaned[4:].isalnum()):
        return False
    rearranged = cleaned[4:] + cleaned[:4]
    numeric = "".join(str(ord(c) - 55) if c.isalpha() else c for c in rearranged)
    return int(numeric) % 97 == 1


def _phone_valid(raw: str) -> bool:
    if raw.count("(") != raw.count(")"):
        return False
    digits = [c for c in raw if c.isdigit()]
    if raw.startswith("+"):
        return 8 <= len(digits) <= 15
    return len(digits) == 10


def _bearer_token_valid(token: str) -> bool:
    # Require at least one digit or token punctuation so English phrases like
    # "bearer responsibilities" do not trigger false positives.
    return any(c.isdigit() or c in "._~+/=-" for c in token)


def _is_strict_sensitive_key(key: str, active_names: FrozenSet[str]) -> bool:
    lowered = key.lower()
    if lowered in active_names:
        return True
    normalized = _CAMEL_BOUNDARY_RE.sub(r"\1_\2", key).lower()
    parts = [p for p in _KEY_SPLIT_RE.split(normalized) if p]
    if any(p in _STRICT_FIELD_SINGLE_TOKENS for p in parts):
        return True
    for a, b in zip(parts, parts[1:]):
        if (a, b) in _STRICT_FIELD_TOKEN_PAIRS:
            return True
    return False


def _is_already_redacted(value: Any, replacement: str = REDACTED_VALUE) -> bool:
    if not isinstance(value, str):
        return False
    return value == replacement or bool(_TOKEN_EXACT_RE.match(value))


@dataclass(frozen=True)
class Detector:
    """A named free-text PII/secret detector."""

    name: str
    pattern: Pattern[str]
    validator: Optional[Callable[[str], bool]] = None
    replacement: Optional[str] = None
    group: int = 0
    matcher: Optional[Callable[[str], List[Tuple[int, int, str]]]] = None

    def find_matches(self, text: str) -> List[Tuple[int, int, str]]:
        """Return ``(start, end, matched_text)`` for all valid matches in ``text``."""
        if self.matcher is not None:
            return self.matcher(text)
        results: List[Tuple[int, int, str]] = []
        for match in self.pattern.finditer(text):
            matched = match.group(self.group)
            if self.validator is None or self.validator(matched):
                results.append((match.start(self.group), match.end(self.group), matched))
        return results


_PEM_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]{1,32}PRIVATE KEY-----[\s\S]{1,16384}?-----END [A-Z0-9 ]{1,32}PRIVATE KEY-----"
)


def _find_pem_matches(text: str) -> List[Tuple[int, int, str]]:
    if "PRIVATE KEY-----" not in text:
        return []
    return [(m.start(), m.end(), m.group(0)) for m in _PEM_RE.finditer(text)]


_IBAN_CANDIDATE_RE = re.compile(
    r"(?<![A-Za-z0-9])[A-Z]{2}\d{2}(?:[ -]?[A-Z0-9]){11,30}(?![A-Za-z0-9])"
)


def _slice_alnum_prefix(raw: str, target_len: int) -> Optional[str]:
    count = 0
    for idx, ch in enumerate(raw):
        if ch.isalnum():
            count += 1
            if count == target_len:
                return raw[: idx + 1]
    return None


def _find_iban_matches(text: str) -> List[Tuple[int, int, str]]:
    results: List[Tuple[int, int, str]] = []
    pos = 0
    n = len(text)
    while pos < n:
        match = _IBAN_CANDIDATE_RE.search(text, pos)
        if match is None:
            break
        start = match.start()
        raw = match.group(0)
        country = raw[:2]
        expected_len = _IBAN_LENGTHS.get(country)
        candidate: Optional[str] = None

        if expected_len is not None:
            sliced = _slice_alnum_prefix(raw, expected_len)
            if sliced is not None:
                end_idx = start + len(sliced)
                # Ensure we stop on a non-alphanumeric boundary (never mid-word).
                if (end_idx == n or not text[end_idx].isalnum()) and _iban_valid(sliced):
                    candidate = sliced
        else:
            trial = raw
            while len(trial.replace(" ", "").replace("-", "")) >= 15:
                if _iban_valid(trial):
                    candidate = trial
                    break
                cut = trial.rfind(" ")
                if cut == -1:
                    break
                trial = trial[:cut]

        if candidate is not None:
            end_idx = start + len(candidate)
            results.append((start, end_idx, candidate))
            pos = end_idx
        else:
            pos = start + 2
    return results


_PRIVATE_KEY_DETECTOR = Detector(
    name="api_key",
    pattern=_PEM_RE,
    matcher=_find_pem_matches,
)

_JWT_DETECTOR = Detector(
    name="jwt",
    pattern=re.compile(
        r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{4,}\.eyJ[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{4,}(?![A-Za-z0-9_-])"
    ),
)

_API_KEY_DETECTOR = Detector(
    name="api_key",
    pattern=re.compile(
        r"(?<![A-Za-z0-9_-])(?:"
        r"sk-[A-Za-z0-9_-]{16,}|"
        r"(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{16,}|"
        r"gh[pousr]_[A-Za-z0-9]{20,}|"
        r"github_pat_[A-Za-z0-9_]{20,}|"
        r"glpat-[A-Za-z0-9_-]{20,}|"
        r"xox[baprs]-[A-Za-z0-9-]{16,}|"
        r"(?:AKIA|ASIA)[0-9A-Z]{16}|"
        r"AIza[0-9A-Za-z_-]{35}|"
        r"hf_[A-Za-z0-9]{20,}|"
        r"npm_[A-Za-z0-9]{20,}|"
        r"SG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}|"
        r"ar_[A-Za-z0-9_-]{16,}"
        r")(?![A-Za-z0-9_-])"
    ),
)

_BEARER_DETECTOR = Detector(
    name="api_key",
    pattern=re.compile(r"(?i:\bbearer)[ \t]+([A-Za-z0-9._~+/=-]{16,})(?![A-Za-z0-9._~+/=-])"),
    validator=_bearer_token_valid,
    group=1,
)

_EMAIL_DETECTOR = Detector(
    name="email",
    pattern=re.compile(
        r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,63}(?![A-Za-z0-9.-])"
    ),
)

_IBAN_DETECTOR = Detector(
    name="iban",
    pattern=_IBAN_CANDIDATE_RE,
    matcher=_find_iban_matches,
)

_CREDIT_CARD_DETECTOR = Detector(
    name="credit_card",
    pattern=re.compile(r"(?<![A-Za-z0-9])\d(?:[ -]?\d){12,18}(?![A-Za-z0-9])"),
    validator=_card_valid,
)

_PHONE_DETECTOR = Detector(
    name="phone",
    pattern=re.compile(
        r"(?<![\w+-])\+\d{1,3}(?:[-. \t]?\(?\d{1,5}\)?){2,5}(?![\w-])"
        r"|(?<![\w-])(?:\(\d{3}\)[-. \t]?|\d{3}[-. \t])\d{3}[-. \t]\d{4}(?![\w-])"
    ),
    validator=_phone_valid,
)

_SSN_DETECTOR = Detector(
    name="ssn",
    pattern=re.compile(
        r"(?<![\w-])(?!000|666|9\d\d)\d{3}-(?!00)\d{2}-(?!0000)\d{4}(?![\w-])"
    ),
)

_IPV4_DETECTOR = Detector(
    name="ipv4",
    pattern=re.compile(
        r"(?<![\w.])(?:(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\.){3}(?:25[0-5]|2[0-4]\d|[01]?\d\d?)(?![\w.])"
    ),
)

STANDARD_DETECTORS: Tuple[Detector, ...] = (
    _PRIVATE_KEY_DETECTOR,
    _JWT_DETECTOR,
    _API_KEY_DETECTOR,
    _BEARER_DETECTOR,
    _EMAIL_DETECTOR,
    _IBAN_DETECTOR,
    _CREDIT_CARD_DETECTOR,
    _PHONE_DETECTOR,
)

STRICT_DETECTORS: Tuple[Detector, ...] = STANDARD_DETECTORS + (
    _SSN_DETECTOR,
    _IPV4_DETECTOR,
)


@dataclass
class CustomRule:
    """Custom regex or callable redaction rule."""

    name: str
    rule: Union[Pattern[str], str, Callable[[str], str]]
    replacement: str = REDACTED_VALUE


RuleInput = Union[CustomRule, Pattern[str], Callable[[str], str]]


class _CompiledRule:
    __slots__ = ("name", "pattern", "fn", "replacement")

    def __init__(self, rule: CustomRule) -> None:
        self.name = rule.name
        self.replacement = rule.replacement
        if callable(rule.rule):
            self.fn: Optional[Callable[[str], str]] = rule.rule
            self.pattern: Optional[Pattern[str]] = None
        else:
            self.fn = None
            self.pattern = re.compile(rule.rule) if isinstance(rule.rule, str) else rule.rule


def _compile_rules(rules: Optional[Sequence[RuleInput]]) -> Tuple[_CompiledRule, ...]:
    if not rules:
        return ()
    compiled: List[_CompiledRule] = []
    for idx, item in enumerate(rules):
        if isinstance(item, CustomRule):
            compiled.append(_CompiledRule(item))
        else:
            compiled.append(_CompiledRule(CustomRule(name=f"custom_{idx}", rule=item)))
    return tuple(compiled)


class RunTokenizer:
    """Thread-safe, deterministic, reversible-within-run tokenizer for PII/secrets.

    Maps each unique ``(detector_name, value)`` pair to a stable HMAC-derived token
    such as ``<TOK:email:a1b2c3d4e5f6>`` so identical values produce identical
    fingerprints while distinct values remain distinguishable during replay.
    Keep the tokenizer in memory for the run only; never export its reverse map.
    """

    def __init__(self, *, salt: str = "") -> None:
        self._key = salt.encode("utf-8")
        self._lock = threading.Lock()
        self._forward: Dict[Tuple[str, str], str] = {}
        self._reverse: Dict[str, str] = {}

    def __len__(self) -> int:
        with self._lock:
            return len(self._forward)

    def __repr__(self) -> str:
        # Never expose raw secrets or salt in repr/logs.
        return f"RunTokenizer(tokens={len(self)})"

    def tokenize(self, detector_name: str, value: str) -> str:
        if _TOKEN_EXACT_RE.match(value):
            return value
        key = (detector_name, value)
        with self._lock:
            existing = self._forward.get(key)
            if existing is not None:
                return existing
            msg = f"{detector_name}:{value}".encode("utf-8")
            digest = hmac.new(self._key, msg, hashlib.sha256).hexdigest()[:12]
            token = f"<TOK:{detector_name}:{digest}>"
            suffix = 1
            while token in self._reverse and self._reverse[token] != value:
                token = f"<TOK:{detector_name}:{digest}_{suffix}>"
                suffix += 1
            self._forward[key] = token
            self._reverse[token] = value
            return token

    def detokenize_text(self, text: str) -> str:
        if "<TOK:" not in text:
            return text
        with self._lock:
            if not self._reverse:
                return text
            reverse = dict(self._reverse)
        return _TOKEN_RE.sub(lambda m: reverse.get(m.group(0), m.group(0)), text)

    def detokenize(self, payload: Any) -> Any:
        if isinstance(payload, str):
            return self.detokenize_text(payload)
        if isinstance(payload, dict):
            return {k: self.detokenize(v) for k, v in payload.items()}
        if isinstance(payload, list):
            return [self.detokenize(v) for v in payload]
        if isinstance(payload, tuple):
            return tuple(self.detokenize(v) for v in payload)
        return payload


@dataclass(frozen=True)
class Finding:
    """A residual PII/secret finding reported by ``scan_payload`` / ``redact-check``."""

    path: str
    detector: str
    preview: str
    span_id: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "span_id": self.span_id,
            "detector": self.detector,
            "path": self.path,
            "preview": self.preview,
        }


def _mask_preview(value: str) -> str:
    if len(value) <= 8:
        return "***"
    return f"{value[:2]}***{value[-2:]}"


def _collect_non_overlapping_matches(
    text: str, detectors: Sequence[Detector]
) -> List[Tuple[int, int, Detector, str]]:
    """Run detectors in precedence order and discard overlapping matches."""
    spans: List[Tuple[int, int, Detector, str]] = []
    for det in detectors:
        for start, end, matched in det.find_matches(text):
            if any(not (end <= s or start >= e) for s, e, _, _ in spans):
                continue
            spans.append((start, end, det, matched))
    spans.sort(key=lambda item: item[0])
    return spans


def _apply_detectors_to_text(
    text: str,
    detectors: Sequence[Detector],
    *,
    replacement: str,
    tokenizer: Optional[RunTokenizer] = None,
) -> str:
    if not text or not detectors:
        return text
    spans = _collect_non_overlapping_matches(text, detectors)
    if not spans:
        return text

    out: List[str] = []
    cursor = 0
    for start, end, det, matched in spans:
        out.append(text[cursor:start])
        if tokenizer is not None:
            out.append(tokenizer.tokenize(det.name, matched))
        else:
            out.append(det.replacement if det.replacement is not None else replacement)
        cursor = end
    out.append(text[cursor:])
    return "".join(out)


def _apply_custom_rules(
    text: str,
    rules: Sequence[_CompiledRule],
    *,
    tokenizer: Optional[RunTokenizer] = None,
) -> str:
    for rule in rules:
        if rule.fn is not None:
            text = rule.fn(text)
        elif rule.pattern is not None:
            if tokenizer is not None:
                rule_name = f"custom:{rule.name}"
                text = rule.pattern.sub(lambda m, rn=rule_name: tokenizer.tokenize(rn, m.group(0)), text)
            else:
                text = rule.pattern.sub(rule.replacement, text)
    return text


class Redactor:
    """Callable redactor suitable for ``agentreplay.init(redact=...)``.

    Exposes ``.profile``, ``.tokenizer``, and ``.detokenize(payload)`` so callers
    using ``tokenize=True`` can reverse tokens within the same run without manually
    constructing a :class:`RunTokenizer`.
    """

    def __init__(
        self,
        *,
        profile: str,
        field_names: FrozenSet[str],
        detectors: Tuple[Detector, ...],
        custom_rules: Tuple[_CompiledRule, ...],
        replacement: str,
        tokenizer: Optional[RunTokenizer],
    ) -> None:
        self.profile = profile
        self.field_names = field_names
        self.detectors = detectors
        self._custom_rules = custom_rules
        self.replacement = replacement
        self.tokenizer = tokenizer

    def _matches_field(self, key: str) -> bool:
        if self.profile == "off":
            return False
        if self.profile == "strict":
            return _is_strict_sensitive_key(key, self.field_names)
        return key.lower() in self.field_names

    def _walk(self, value: Any) -> Any:
        if isinstance(value, dict):
            result: Dict[Any, Any] = {}
            for k, v in value.items():
                if isinstance(k, str) and self._matches_field(k):
                    if _is_already_redacted(v, self.replacement):
                        result[k] = v
                    elif self.tokenizer is not None and isinstance(v, str):
                        result[k] = self.tokenizer.tokenize(f"field:{k.lower()}", v)
                    else:
                        result[k] = self.replacement
                else:
                    result[k] = self._walk(v)
            return result
        if isinstance(value, list):
            return [self._walk(v) for v in value]
        if isinstance(value, tuple):
            return tuple(self._walk(v) for v in value)
        if isinstance(value, str):
            if _is_already_redacted(value, self.replacement):
                return value
            updated = _apply_detectors_to_text(
                value, self.detectors, replacement=self.replacement, tokenizer=self.tokenizer
            )
            if self._custom_rules:
                updated = _apply_custom_rules(updated, self._custom_rules, tokenizer=self.tokenizer)
            return updated
        return value

    def __call__(self, payload: Any) -> Any:
        if self.profile == "off" and not self._custom_rules:
            return payload
        return self._walk(payload)

    def detokenize(self, payload: Any) -> Any:
        """Reverse deterministic tokens produced during this run."""
        if self.tokenizer is None:
            raise ValueError("detokenize() requires tokenize=True or an explicit RunTokenizer")
        return self.tokenizer.detokenize(payload)


def create_redactor(
    *,
    profile: str = "standard",
    field_names: Optional[Iterable[str]] = None,
    detectors: Optional[Sequence[Detector]] = None,
    custom_rules: Optional[Sequence[RuleInput]] = None,
    replacement: str = REDACTED_VALUE,
    tokenize: bool = False,
    tokenizer: Optional[RunTokenizer] = None,
    salt: str = "",
) -> Redactor:
    """Build a ``Config.redact`` callback for Redaction v2.

    Profiles:
    - ``"off"``: leaves payloads unchanged (unless ``custom_rules`` are supplied).
    - ``"standard"``: masks ``DEFAULT_PII_FIELD_NAMES`` and scans free-text strings
      with ``STANDARD_DETECTORS`` (private keys, JWT, API key / Bearer, email,
      mod-97 IBAN, Luhn-checked card, phone).
    - ``"strict"``: ``"standard"`` plus ``ssn`` and ``ipv4`` detectors and compound
      sensitive field-name matching (e.g. ``user_email``, ``clientSecret``).
    """
    if profile not in VALID_PROFILES:
        raise ValueError(
            f"Unknown redaction profile {profile!r}; expected one of {sorted(VALID_PROFILES)}"
        )

    active_names = frozenset(
        n.lower() for n in (field_names if field_names is not None else DEFAULT_PII_FIELD_NAMES)
    )
    if detectors is not None:
        active_detectors: Tuple[Detector, ...] = tuple(detectors)
    elif profile == "strict":
        active_detectors = STRICT_DETECTORS
    elif profile == "standard":
        active_detectors = STANDARD_DETECTORS
    else:
        active_detectors = ()

    active_tokenizer = (
        tokenizer if tokenizer is not None else (RunTokenizer(salt=salt) if tokenize else None)
    )
    return Redactor(
        profile=profile,
        field_names=active_names,
        detectors=active_detectors,
        custom_rules=_compile_rules(custom_rules),
        replacement=replacement,
        tokenizer=active_tokenizer,
    )


def scan_payload(
    payload: Any,
    *,
    profile: str = "standard",
    field_names: Optional[Iterable[str]] = None,
    custom_rules: Optional[Sequence[RuleInput]] = None,
    replacement: str = REDACTED_VALUE,
    span_id: Optional[str] = None,
    _path: str = "$",
) -> List[Finding]:
    """Scan a payload (dict/list/tuple/str) for residual PII or secrets."""
    if profile not in VALID_PROFILES:
        raise ValueError(
            f"Unknown redaction profile {profile!r}; expected one of {sorted(VALID_PROFILES)}"
        )

    compiled_rules = _compile_rules(custom_rules)
    if profile == "off" and not compiled_rules:
        return []

    active_names = frozenset(
        n.lower() for n in (field_names if field_names is not None else DEFAULT_PII_FIELD_NAMES)
    )
    detectors: Tuple[Detector, ...] = (
        STRICT_DETECTORS if profile == "strict" else (STANDARD_DETECTORS if profile == "standard" else ())
    )
    findings: List[Finding] = []

    def _matches_field(key: str) -> bool:
        if profile == "off":
            return False
        if profile == "strict":
            return _is_strict_sensitive_key(key, active_names)
        return key.lower() in active_names

    def _scan(value: Any, path: str) -> None:
        if isinstance(value, dict):
            for k, v in value.items():
                child_path = f"{path}.{k}"
                if isinstance(k, str) and _matches_field(k):
                    if (
                        v is None
                        or v == ""
                        or v == {}
                        or v == []
                        or v == ()
                        or isinstance(v, bool)
                        or _is_already_redacted(v, replacement)
                    ):
                        continue
                    findings.append(
                        Finding(
                            path=child_path,
                            detector=f"field:{k.lower()}",
                            preview="***" if isinstance(v, (dict, list, tuple)) else _mask_preview(str(v)),
                            span_id=span_id,
                        )
                    )
                else:
                    _scan(v, child_path)
        elif isinstance(value, (list, tuple)):
            for idx, item in enumerate(value):
                _scan(item, f"{path}[{idx}]")
        elif isinstance(value, str):
            if not value or _is_already_redacted(value, replacement):
                return
            for _, _, det, matched in _collect_non_overlapping_matches(value, detectors):
                findings.append(
                    Finding(
                        path=path,
                        detector=det.name,
                        preview=_mask_preview(matched),
                        span_id=span_id,
                    )
                )
            for rule in compiled_rules:
                if rule.pattern is not None:
                    for match in rule.pattern.finditer(value):
                        findings.append(
                            Finding(
                                path=path,
                                detector=f"custom:{rule.name}",
                                preview=_mask_preview(match.group(0)),
                                span_id=span_id,
                            )
                        )

    _scan(payload, _path)
    return findings


def scan_trace(
    trace: Dict[str, Any],
    *,
    profile: str = "standard",
    field_names: Optional[Iterable[str]] = None,
    custom_rules: Optional[Sequence[RuleInput]] = None,
    replacement: str = REDACTED_VALUE,
) -> List[Finding]:
    """Scan every span in a recorded trace dict (``{"spans": [...]}``)."""
    findings: List[Finding] = []
    for idx, span in enumerate(trace.get("spans", [])):
        if not isinstance(span, dict):
            continue
        span_id = str(span.get("id") or span.get("span_id") or f"span[{idx}]")
        for key, value in span.items():
            if key in _SPAN_METADATA_KEYS:
                continue
            findings.extend(
                scan_payload(
                    value,
                    profile=profile,
                    field_names=field_names,
                    custom_rules=custom_rules,
                    replacement=replacement,
                    span_id=span_id,
                    _path=f"$.{key}",
                )
            )
    return findings


def redact_fields(
    field_names: Optional[Iterable[str]] = None, *, replacement: str = REDACTED_VALUE
) -> RedactFn:
    """Build a ``Config.redact`` callback that masks values of known PII/secret fields.

    Walks a span's input/output dict recursively (including nested lists),
    replacing the value of any dict key whose name matches (case-insensitive)
    one of ``field_names`` (default: ``DEFAULT_PII_FIELD_NAMES``) with ``replacement``.
    Does not scan free text; use :func:`create_redactor` or :data:`redact_pii` for
    free-text PII detection.
    """
    names = {n.lower() for n in (field_names if field_names is not None else DEFAULT_PII_FIELD_NAMES)}

    def _walk(value: Any) -> Any:
        if isinstance(value, dict):
            return {
                k: (replacement if isinstance(k, str) and k.lower() in names else _walk(v))
                for k, v in value.items()
            }
        if isinstance(value, list):
            return [_walk(v) for v in value]
        return value

    def _redact(payload: dict) -> dict:
        return _walk(payload)

    return _redact


redact_pii: Redactor = create_redactor(profile="standard")
