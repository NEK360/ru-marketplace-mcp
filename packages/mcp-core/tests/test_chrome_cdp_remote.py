"""Offline coverage for authenticated remote CDP configuration.

These tests do not create a Cloudflare session or contact external services.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

import pytest
from mcp_core.transport import cdp_probe, chrome_cdp


ENDPOINT = "wss://api.cloudflare.com/client/v4/accounts/test-account/browser-run/devtools/browser"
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
        "wss://user:password@api.cloudflare.com/client/v4/accounts/a/browser-run/devtools/browser",
        "wss://example.com/devtools/browser#fragment",
        "wss://evil.example/client/v4/accounts/a/browser-run/devtools/browser",
        "wss://api.cloudflare.com:8443/client/v4/accounts/a/browser-run/devtools/browser",
        "wss://api.cloudflare.com/client/v4/accounts/a/other/browser",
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


@pytest.mark.parametrize(
    "token",
    [
        "contains" + chr(10) + "newline",
        "contains" + chr(13) + "carriage-return",
        "contains" + chr(127) + "delete",
    ],
)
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
async def test_remote_browser_session_is_authenticated_and_reused(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {"connect_count": 0}

    class FakeBrowser:
        def is_connected(self) -> bool:
            return True

    class FakeChromium:
        async def connect_over_cdp(self, endpoint: str, **kwargs: object) -> FakeBrowser:
            captured["endpoint"] = endpoint
            captured.update(kwargs)
            captured["connect_count"] = int(captured["connect_count"]) + 1
            return FakeBrowser()

    class FakePlaywright:
        chromium = FakeChromium()

    class FakeManager:
        async def start(self) -> FakePlaywright:
            return FakePlaywright()

        async def __aexit__(self, *_args: object) -> None:
            return None

    monkeypatch.setattr(chrome_cdp, "async_playwright", lambda: FakeManager())
    monkeypatch.setattr(chrome_cdp, "_REMOTE_CDP_MODE", True)
    monkeypatch.setattr(chrome_cdp, "CDP_URL", ENDPOINT)
    monkeypatch.setattr(chrome_cdp, "_REMOTE_CDP_AUTH_TOKEN", TOKEN)
    monkeypatch.setattr(chrome_cdp, "_REMOTE_PLAYWRIGHT_MANAGER", None)
    monkeypatch.setattr(chrome_cdp, "_REMOTE_BROWSER", None)
    monkeypatch.setattr(chrome_cdp, "_REMOTE_BROWSER_LOOP", None)
    monkeypatch.setattr(chrome_cdp, "_REMOTE_BROWSER_LOCK", None)

    async with chrome_cdp._attach_browser() as first:
        assert first.is_connected()
    async with chrome_cdp._attach_browser() as second:
        assert second is first

    assert captured["endpoint"] == ENDPOINT
    assert captured["headers"] == {"Authorization": f"Bearer {TOKEN}"}
    assert captured["connect_count"] == 1
    assert TOKEN not in str(captured["endpoint"])


@pytest.mark.asyncio
async def test_remote_browser_channel_uses_the_shared_playwright_session(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    class FakeSession:
        async def send(self, method: str, params: dict[str, object]) -> dict[str, object]:
            captured["method"] = method
            captured["params"] = params
            return {"targetId": "target-1"}

        async def detach(self) -> None:
            captured["detached"] = True

    class FakeBrowser:
        async def new_browser_cdp_session(self) -> FakeSession:
            captured["session_created"] = True
            return FakeSession()

    @asynccontextmanager
    async def fake_attach_browser():
        yield FakeBrowser()

    monkeypatch.setattr(chrome_cdp, "_REMOTE_CDP_MODE", True)
    monkeypatch.setattr(chrome_cdp, "_attach_browser", fake_attach_browser)

    async with chrome_cdp._browser_cdp_channel() as channel:
        result = await channel._send("Target.createTarget", {"url": "https://example.com"})

    assert result == {"targetId": "target-1"}
    assert captured["method"] == "Target.createTarget"
    assert captured["session_created"] is True
    assert captured["detached"] is True


def test_remote_endpoint_status_does_not_claim_a_live_handshake(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(chrome_cdp, "_REMOTE_CDP_MODE", True)

    status = chrome_cdp.cdp_endpoint_status()

    assert status["reachable"] is None
    assert "probe_session" in status["reason"]
