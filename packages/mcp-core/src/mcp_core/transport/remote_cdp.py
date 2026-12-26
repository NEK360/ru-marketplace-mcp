"""Authenticated remote CDP transport for Cloudflare Browser Run.

The service token is kept in memory and sent only as an Authorization header.
The remote browser session is reused by one API process to respect provider
session-creation limits.
"""
# START_MODULE_CONTRACT
# PURPOSE: Manage an authenticated Cloudflare Browser Run CDP session.
# SCOPE: Strict endpoint/token validation, Bearer headers, one shared Playwright connection and browser-level CDP commands.
# DEPENDS: Playwright; stdlib asyncio,os,re,contextlib,collections.abc.
# LINKS: M-CHROME-CDP; M-REMOTE-CDP; R-CDP-PORT-OWNER; R-CDP-SIM-S4.
# END_MODULE_CONTRACT
# START_MODULE_MAP
# remote_cdp_config: Validate the credential-free Cloudflare Browser Run WSS endpoint and separate API token.
# remote_cdp_headers: Build the Bearer Authorization header without putting the token in the URL.
# RemoteBrowserSession: Own one authenticated Browser Run browser connection for the API process.
# RemoteBrowserSession.get_browser: Reconnect only when the shared browser session is no longer connected.
# RemoteBrowserSession.browser_cdp_channel: Issue browser-level CDP commands through a Playwright CDPSession.
# PlaywrightBrowserCdpChannel: Adapt browser-level CDP commands to a Playwright CDPSession.
# END_MODULE_MAP

from __future__ import annotations

import asyncio
import os
import re
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import urlsplit

from playwright.async_api import Browser, async_playwright


def remote_cdp_config(environ: Mapping[str, str] | None = None) -> tuple[str | None, str | None]:
    """Read an authenticated remote CDP endpoint without exposing credentials."""
    env = os.environ if environ is None else environ
    endpoint = (env.get("CHROME_CDP_WS_ENDPOINT") or "").strip()
    if not endpoint:
        return None, None
    try:
        parts = urlsplit(endpoint)
        port = parts.port
    except ValueError as exc:
        raise ValueError("CHROME_CDP_WS_ENDPOINT must be a valid Cloudflare Browser Run URL") from exc
    if (
        parts.scheme != "wss"
        or parts.hostname != "api.cloudflare.com"
        or port not in (None, 443)
        or not re.fullmatch(r"/client/v4/accounts/[^/]+/browser-run/devtools/browser", parts.path)
        or parts.username is not None
        or parts.password is not None
        or parts.fragment
    ):
        raise ValueError(
            "CHROME_CDP_WS_ENDPOINT must use the Cloudflare Browser Run wss:// endpoint without embedded credentials"
        )
    token = (env.get("CHROME_CDP_AUTH_TOKEN") or "").strip()
    if not token:
        raise ValueError("CHROME_CDP_AUTH_TOKEN is required with CHROME_CDP_WS_ENDPOINT")
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in token):
        raise ValueError("CHROME_CDP_AUTH_TOKEN must not contain control characters")
    return endpoint, token


def remote_cdp_headers(token: str | None) -> dict[str, str]:
    """Return the remote CDP authentication header; never embed the token in a URL."""
    if not token:
        return {}
    return {"Authorization": f"Bearer {token}"}


class PlaywrightBrowserCdpChannel:
    """Browser-level CDP commands over the shared Playwright connection."""

    def __init__(self, session: Any) -> None:
        self._session = session

    async def _send(self, method: str, params: dict[str, Any] | None = None) -> Any:
        return await self._session.send(method, params or {})


class RemoteBrowserSession:
    """Own and reuse one authenticated Cloudflare Browser Run session."""

    def __init__(self, endpoint: str, token: str) -> None:
        self.endpoint = endpoint
        self.token = token
        self._manager: Any = None
        self._browser: Browser | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._lock: asyncio.Lock | None = None

    async def get_browser(self) -> Browser:
        """Acquire one authenticated remote browser session and reuse it across calls."""
        loop = asyncio.get_running_loop()
        if self._loop is not None and self._loop is not loop:
            raise RuntimeError("the shared remote Browser Run session is bound to another event loop")
        if self._lock is None:
            self._lock = asyncio.Lock()
            self._loop = loop

        async with self._lock:
            if self._browser is not None and self._browser.is_connected():
                return self._browser

            if self._manager is not None:
                try:
                    await self._manager.__aexit__(None, None, None)
                except Exception:
                    pass
                self._manager = None
                self._browser = None

            manager = async_playwright()
            playwright = await manager.start()
            try:
                browser = await playwright.chromium.connect_over_cdp(
                    self.endpoint,
                    headers=remote_cdp_headers(self.token),
                    timeout=10_000,
                )
            except Exception:
                await manager.__aexit__(None, None, None)
                raise

            self._manager = manager
            self._browser = browser
            self._loop = loop
            return browser

    @asynccontextmanager
    async def browser_cdp_channel(self) -> AsyncIterator[PlaywrightBrowserCdpChannel]:
        """Yield browser-level commands through the shared Playwright connection."""
        browser = await self.get_browser()
        session = await browser.new_browser_cdp_session()
        try:
            yield PlaywrightBrowserCdpChannel(session)
        finally:
            try:
                await asyncio.wait_for(session.detach(), timeout=8.0)
            except Exception:
                pass
