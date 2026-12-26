"""Offline coverage for authenticated remote CDP configuration.

These tests do not create a Cloudflare session or contact external services.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

import pytest

from mcp_core.transport import cdp_probe, chrome_cdp


ENDPOINT = "wss://api.cloudflare.com/client/v4/accounts/test-account/browser-run/devtools/browser?keep_alive=600000"
TOKEN = "test-token-not-a-real-secret"


def test_remote_cdp_config_accepts_wss_and_keeps_token_separate() -> None:
    endpoint, token = chrome_cdp._remote_cdp_config(
        {
            "CHROME_CDP_WS_ENDPOINT": ENDPOINT,
            "CHROME_CDP_AUTH_TOKEN": TOKEN,
        }
    )

    assert endpoint == ENDPOINT
    assert token == TOKEN
    assert TOKEN not in endpoint


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://api.cloudflare.com/client/v4/accounts/a/browser-run/devtools/browser",
        "ws://api.cloudflare.com/client/v4/accounts/a/browser-run/devtools/browser",
        "wss:///missing-host",
        "wss://user:password@example.com/devtools/browser",
        "wss://example.com/devtools/browser#fragment",
    ],
)
def test_remote_cdp_config_rejects_unsafe_endpoint_shapes(endpoint: str) -> None:
    with pytest.raises(ValueError):
        chrome_cdp._remote_cdp_config(
            {
                "CHROME_CDP_WS_ENDPOINT": endpoint,
                "CHROME_CDP_AUTH_TOKEN": TOKEN,
            }
        )


def test_remote_cdp_config_requires_a_separate_bearer_token() -> None:
    with pytest.raises(ValueError, match="CHROME_CDP_AUTH_TOKEN"):
        chrome_cdp._remote_cdp_config({"CHROME_CDP_WS_ENDPOINT": ENDPOINT})


@pytest.mark.parametrize("token", ["contains\\nnewline", "contains\\rcarriage-return", "contains\\x7fdelete"])
def test_remote_cdp_config_rejects_control_characters_in_bearer_token(token: str) -> None:
    with pytest.raises(ValueError, match="control characters"):
        chrome_cdp._remote_cdp_config(
            {
                "CHROME_CDP_WS_ENDPOINT": ENDPOINT,
                "CHROME_CDP_AUTH_TOKEN": token,
            }
        )


def test_remote_probe_does_not_try_to_start_or_probe_local_chrome(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(chrome_cdp, "_REMOTE_CDP_MODE", True)
    monkeypatch.setattr(
        chrome_cdp,
        "_probe_cdp_port",
        lambda **_: pytest.fail("remote mode must not probe a local TCP CDP port"),
    )

    probe = chrome_cdp._probe_active_cdp()

    assert probe.state is cdp_probe.CdpPortState.READY
    assert probe.version == "remote CDP endpoint configured"


def test_remote_browser_ws_url_is_used_without_local_http_discovery(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(chrome_cdp, "_REMOTE_CDP_MODE", True)
    monkeypatch.setattr(chrome_cdp, "_REMOTE_CDP_WS_ENDPOINT", ENDPOINT)
    monkeypatch.setattr(
        chrome_cdp,
        "_cdp_http_json",
        lambda *_args, **_kwargs: pytest.fail("remote mode must not call /json/version"),
    )

    assert chrome_cdp._browser_ws_url() == ENDPOINT


@pytest.mark.asyncio
async def test_playwright_remote_attach_sends_bearer_header(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    class FakeBrowser:
        async def close(self) -> None:
            return None

    class FakeChromium:
        async def connect_over_cdp(self, endpoint: str, **kwargs: object) -> FakeBrowser:
            captured["endpoint"] = endpoint
            captured.update(kwargs)
            return FakeBrowser()

    class FakePlaywright:
        chromium = FakeChromium()

    @asynccontextmanager
    async def fake_async_playwright():
        yield FakePlaywright()

    monkeypatch.setattr(chrome_cdp, "async_playwright", fake_async_playwright)
    monkeypatch.setattr(chrome_cdp, "_REMOTE_CDP_MODE", True)
    monkeypatch.setattr(chrome_cdp, "CDP_URL", ENDPOINT)
    monkeypatch.setattr(chrome_cdp, "_REMOTE_CDP_AUTH_TOKEN", TOKEN)

    async with chrome_cdp._attach_browser():
        pass

    assert captured["endpoint"] == ENDPOINT
    assert captured["headers"] == {"Authorization": f"Bearer {TOKEN}"}
    assert TOKEN not in str(captured["endpoint"])


def test_remote_endpoint_status_does_not_claim_a_live_handshake(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(chrome_cdp, "_REMOTE_CDP_MODE", True)

    status = chrome_cdp.cdp_endpoint_status()

    assert status["reachable"] is None
    assert "probe_session" in status["reason"]
