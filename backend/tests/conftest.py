"""Shared test fixtures.

Two safety nets run for every test:
- No real network: resolving any non-local host fails, so a unit test can never spend
  Groq or Tavily quota by accident. Mock HTTP with respx or fakes instead.
- Clean settings: environment variables that match a Settings field are removed, so tests
  never pick up real keys or limits from the machine.
"""

import socket

import pytest

from app.core.config import Settings

_LOCAL_HOSTS = {None, "localhost", "127.0.0.1", "::1", "test", "testserver"}
_real_getaddrinfo = socket.getaddrinfo


def _guarded_getaddrinfo(host, *args, **kwargs):
    name = host.decode() if isinstance(host, bytes) else host
    if name in _LOCAL_HOSTS:
        return _real_getaddrinfo(host, *args, **kwargs)
    raise RuntimeError(
        f"Unit tests must not call real APIs (tried to resolve {name!r}). Mock it with respx."
    )


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", _guarded_getaddrinfo)


@pytest.fixture(autouse=True)
def _clean_settings_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)


@pytest.fixture
def settings() -> Settings:
    """Settings with defaults only, no .env file."""
    return Settings(_env_file=None)
