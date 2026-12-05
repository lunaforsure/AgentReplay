"""report_result retries with a stable execution_id."""
from __future__ import annotations

from types import SimpleNamespace

import httpx
import pytest

from agentreplay.regression import client as client_module
from agentreplay.replay.exceptions import TraceFetchError


def _result():
    return SimpleNamespace(case_id="case-1", trials=3, passes=3, trial_results=[])


class _FlakyClient:
    """Fails with a timeout `failures` times, then returns 201."""

    def __init__(self, failures: int):
        self.failures = failures
        self.bodies = []

    def post(self, url, json=None, headers=None):
        self.bodies.append(json)
        if len(self.bodies) <= self.failures:
            raise httpx.ConnectTimeout("simulated timeout")
        return SimpleNamespace(status_code=201, text="")

    def close(self):
        pass


def test_retry_reuses_same_execution_id(monkeypatch):
    fake = _FlakyClient(failures=2)
    monkeypatch.setattr(client_module, "_build_client", lambda timeout: fake)

    client_module.report_result(_result(), endpoint="http://x", api_key="k", verdict="pass")

    assert len(fake.bodies) == 3
    ids = {b["execution_id"] for b in fake.bodies}
    assert len(ids) == 1 and None not in ids


def test_separate_calls_get_distinct_execution_ids(monkeypatch):
    fake = _FlakyClient(failures=0)
    monkeypatch.setattr(client_module, "_build_client", lambda timeout: fake)

    client_module.report_result(_result(), endpoint="http://x", api_key="k", verdict="pass")
    client_module.report_result(_result(), endpoint="http://x", api_key="k", verdict="pass")

    assert fake.bodies[0]["execution_id"] != fake.bodies[1]["execution_id"]


def test_gives_up_after_max_attempts(monkeypatch):
    fake = _FlakyClient(failures=99)
    monkeypatch.setattr(client_module, "_build_client", lambda timeout: fake)

    with pytest.raises(TraceFetchError):
        client_module.report_result(
            _result(), endpoint="http://x", api_key="k", verdict="pass", max_attempts=2
        )
    assert len(fake.bodies) == 2
