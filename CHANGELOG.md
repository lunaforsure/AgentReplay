# Changelog

All notable changes are documented here. Format based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- Redaction v2: free-text PII/secret detectors (email, phone, Luhn-checked card numbers,
  API-key shapes, JWTs, mod-97 IBANs), named profiles (`off`, `standard`, `strict`) with
  custom regex/callable rules, deterministic reversible-within-run tokenization, and
  `agentreplay redact-check <run>` CLI verification (#112).
- Open-source readiness: contributing guide, code of conduct, issue/PR templates,
  security policy, secret scanning, CodeQL, DCO check, and complete `.env.example`
  files for the SDK, ingest API and web viewer.

### Changed
- CI pinned to `ubuntu-24.04` (Python 3.9 is unavailable on `ubuntu-latest`).

### Fixed
- Dashboard: hourly and daily windows now follow the viewer's IANA timezone, so
  days that cross a daylight-saving change show 23 or 25 hours with no missing
  or duplicated hour (#148).