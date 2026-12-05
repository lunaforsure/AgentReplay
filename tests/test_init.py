import threading

import pytest

import agentreplay
from agentreplay import _state
from agentreplay import exporter as exporter_module
from agentreplay.config import DEFAULT_ENDPOINT
from agentreplay.exceptions import ConfigurationError

ENV_VARS = (
    "AGENTREPLAY_API_KEY",
    "AGENTREPLAY_PROJECT_ID",
    "AGENTREPLAY_ENDPOINT",
    "AGENTREPLAY_ENVIRONMENT",
    "AGENTREPLAY_AGENT_VERSION",
    "AGENTREPLAY_FRAMEWORK",
)


@pytest.fixture(autouse=True)
def _clean_state(monkeypatch):
    _state.reset()
    for var in ENV_VARS:
        monkeypatch.delenv(var, raising=False)
    yield
    _state.reset()


def test_init_with_explicit_args():
    config = agentreplay.init(api_key="key123", project_id="proj1")

    assert config.api_key == "key123"
    assert config.project_id == "proj1"
    assert config.endpoint == DEFAULT_ENDPOINT
    assert config.environment == "development"
    assert config.enabled is True
    assert agentreplay.is_initialized() is True
    assert agentreplay.get_config() is config


def test_init_reads_env_vars(monkeypatch):
    monkeypatch.setenv("AGENTREPLAY_API_KEY", "env-key")
    monkeypatch.setenv("AGENTREPLAY_PROJECT_ID", "env-proj")
    monkeypatch.setenv("AGENTREPLAY_ENDPOINT", "https://custom.example.com")
    monkeypatch.setenv("AGENTREPLAY_ENVIRONMENT", "production")

    config = agentreplay.init()

    assert config.api_key == "env-key"
    assert config.project_id == "env-proj"
    assert config.endpoint == "https://custom.example.com"
    assert config.environment == "production"


def test_explicit_args_override_env(monkeypatch):
    monkeypatch.setenv("AGENTREPLAY_API_KEY", "env-key")
    monkeypatch.setenv("AGENTREPLAY_PROJECT_ID", "env-proj")

    config = agentreplay.init(api_key="explicit-key", project_id="proj1")

    assert config.api_key == "explicit-key"
    assert config.project_id == "proj1"


def test_missing_credentials_raises():
    with pytest.raises(ConfigurationError):
        agentreplay.init()


def test_disabled_mode_skips_validation():
    config = agentreplay.init(enabled=False)

    assert config.enabled is False
    assert config.api_key is None
    assert agentreplay.is_initialized() is True


def test_get_config_before_init_raises():
    with pytest.raises(ConfigurationError):
        agentreplay.get_config()


def test_is_initialized_before_init_is_false():
    assert agentreplay.is_initialized() is False


def test_redact_callback_stored():
    def redact_fn(payload):
        return payload

    config = agentreplay.init(api_key="k", project_id="p", redact=redact_fn)

    assert config.redact is redact_fn


def test_reinit_replaces_global_config():
    agentreplay.init(api_key="key1", project_id="proj1")
    config2 = agentreplay.init(api_key="key2", project_id="proj2")

    assert agentreplay.get_config() is config2
    assert agentreplay.get_config().api_key == "key2"


def test_init_with_explicit_agent_version_and_framework(monkeypatch):
    # Explicit args win even if git detection would return something else.
    monkeypatch.setattr(agentreplay, "_detect_git_sha", lambda: "deadbeef")

    config = agentreplay.init(
        api_key="key", project_id="proj", agent_version="v1.2.3", framework="langgraph"
    )

    assert config.agent_version == "v1.2.3"
    assert config.framework == "langgraph"


def test_init_reads_agent_version_and_framework_env_vars(monkeypatch):
    monkeypatch.setattr(agentreplay, "_detect_git_sha", lambda: "deadbeef")
    monkeypatch.setenv("AGENTREPLAY_AGENT_VERSION", "env-version")
    monkeypatch.setenv("AGENTREPLAY_FRAMEWORK", "crewai")

    config = agentreplay.init(api_key="key", project_id="proj")

    assert config.agent_version == "env-version"
    assert config.framework == "crewai"


def test_agent_version_defaults_to_git_sha_when_unset(monkeypatch):
    monkeypatch.setattr(agentreplay, "_detect_git_sha", lambda: "abc1234")

    config = agentreplay.init(api_key="key", project_id="proj")

    assert config.agent_version == "abc1234"


def test_agent_version_none_when_git_sha_unavailable(monkeypatch):
    monkeypatch.setattr(agentreplay, "_detect_git_sha", lambda: None)

    config = agentreplay.init(api_key="key", project_id="proj")

    assert config.agent_version is None
    assert config.framework is None


def test_detect_git_sha_returns_none_on_subprocess_error(monkeypatch):
    import subprocess

    def _raise(*args, **kwargs):
        raise FileNotFoundError("git not found")

    monkeypatch.setattr(subprocess, "run", _raise)

    assert agentreplay._detect_git_sha() is None


def test_detect_git_sha_returns_none_on_nonzero_exit(monkeypatch):
    import subprocess

    class _Result:
        returncode = 128
        stdout = ""

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: _Result())

    assert agentreplay._detect_git_sha() is None


def test_detect_git_sha_returns_stripped_stdout(monkeypatch):
    import subprocess

    class _Result:
        returncode = 0
        stdout = "abc1234\n"

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: _Result())

    assert agentreplay._detect_git_sha() == "abc1234"


def test_init_does_not_require_project_id(monkeypatch):
    monkeypatch.delenv("AGENTREPLAY_PROJECT_ID", raising=False)
    config = agentreplay.init(api_key="key-only")
    assert config.api_key == "key-only"
    assert config.project_id is None


@pytest.mark.parametrize("bad_batch_size", [0, -1, -100, False, True, 1.5, "10", None])
def test_init_rejects_invalid_max_batch_size(monkeypatch, bad_batch_size):
    thread_created = False

    def _forbid_thread(*args, **kwargs):
        nonlocal thread_created
        thread_created = True
        raise AssertionError("Thread should not be created for invalid max_batch_size")

    monkeypatch.setattr(exporter_module.threading, "Thread", _forbid_thread)

    with pytest.raises(ConfigurationError, match="max_batch_size"):
        agentreplay.init(api_key="key123", max_batch_size=bad_batch_size)

    assert thread_created is False
    assert agentreplay.is_initialized() is False
    assert _state.get_exporter() is None


@pytest.mark.parametrize(
    "bad_interval",
    [0, 0.0, -0.0, -1, -0.5, float("nan"), float("inf"), float("-inf"), False, True, "5.0", None],
)
def test_init_rejects_invalid_flush_interval(monkeypatch, bad_interval):
    thread_created = False

    def _forbid_thread(*args, **kwargs):
        nonlocal thread_created
        thread_created = True
        raise AssertionError("Thread should not be created for invalid flush_interval")

    monkeypatch.setattr(exporter_module.threading, "Thread", _forbid_thread)

    with pytest.raises(ConfigurationError, match="flush_interval"):
        agentreplay.init(api_key="key123", flush_interval=bad_interval)

    assert thread_created is False
    assert agentreplay.is_initialized() is False
    assert _state.get_exporter() is None


def test_init_rejects_invalid_exporter_config_even_when_disabled(monkeypatch):
    with pytest.raises(ConfigurationError, match="max_batch_size"):
        agentreplay.init(enabled=False, max_batch_size=0)
    assert agentreplay.is_initialized() is False

    with pytest.raises(ConfigurationError, match="flush_interval"):
        agentreplay.init(enabled=False, flush_interval=float("nan"))
    assert agentreplay.is_initialized() is False


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_batch_size": 0},
        {"max_batch_size": -1},
        {"flush_interval": 0},
        {"flush_interval": -1},
        {"flush_interval": float("nan")},
        {"flush_interval": float("inf")},
        {"flush_interval": float("-inf")},
    ],
)
def test_invalid_reinit_preserves_sdk_state_and_running_exporter(monkeypatch, kwargs):
    initial_config = agentreplay.init(
        api_key="initial-key",
        project_id="initial-proj",
        flush_interval=10.0,
        max_batch_size=25,
    )
    initial_run_id = agentreplay.get_run_id()
    initial_exporter = _state.get_exporter()
    assert initial_exporter is not None
    initial_thread = initial_exporter._thread
    assert initial_thread is not None and initial_thread.is_alive()

    shutdown_called = False
    original_shutdown = initial_exporter.shutdown

    def _spy_shutdown():
        nonlocal shutdown_called
        shutdown_called = True
        original_shutdown()

    monkeypatch.setattr(initial_exporter, "shutdown", _spy_shutdown)

    thread_calls = 0
    real_thread = threading.Thread

    def _spy_thread(*args, **kw):
        nonlocal thread_calls
        thread_calls += 1
        return real_thread(*args, **kw)

    monkeypatch.setattr(exporter_module.threading, "Thread", _spy_thread)

    with pytest.raises(ConfigurationError):
        agentreplay.init(api_key="new-key", project_id="new-proj", **kwargs)

    assert shutdown_called is False
    assert thread_calls == 0
    assert agentreplay.is_initialized() is True
    assert agentreplay.get_config() is initial_config
    assert agentreplay.get_run_id() == initial_run_id
    assert _state.get_exporter() is initial_exporter
    assert initial_exporter._thread is initial_thread
    assert initial_exporter._thread.is_alive()
    assert initial_exporter._flush_interval == 10.0
    assert initial_exporter._max_batch_size == 25


@pytest.mark.parametrize("flush_interval,max_batch_size", [(0.05, 1), (5, 10), (10.0, 100)])
def test_init_accepts_positive_batch_size_and_flush_interval(flush_interval, max_batch_size):
    config = agentreplay.init(
        api_key="key123",
        project_id="proj1",
        flush_interval=flush_interval,
        max_batch_size=max_batch_size,
    )
    exporter = _state.get_exporter()
    assert config.enabled is True
    assert exporter is not None
    assert exporter._flush_interval == flush_interval
    assert exporter._max_batch_size == max_batch_size
    assert exporter._thread is not None and exporter._thread.is_alive()
    agentreplay.shutdown()
