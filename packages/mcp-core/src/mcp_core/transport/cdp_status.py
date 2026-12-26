"""CDP reachability and browser-window status helpers.

The runtime object is the owning chrome_cdp module. Passing it explicitly keeps
these diagnostic functions separate without creating a circular import.
"""


# START_MODULE_CONTRACT
# PURPOSE: Report local or remote CDP status and control the local browser window.
# SCOPE: Reachability reports, local target/window state, and operator-facing browser show action.
# DEPENDS: mcp_core.transport.cdp_probe; stdlib typing and collections.abc.
# LINKS: M-CHROME-CDP; M-CDP-PROBE; R-CDP-PORT-OWNER; R-CDP-SIM-S4.
# END_MODULE_CONTRACT
# START_MODULE_MAP
# cdp_unavailable_reason: Explain why the configured local CDP endpoint cannot be reached.
# is_off_screen: Detect the off-screen position used by the local stealth launcher.
# window_state: Name a local browser window's visible, off-screen or minimized state.
# show_bounds: Keep a usable local window size or select a readable fallback.
# cdp_endpoint_status: Report local /json state or remote configuration without a false live claim.
# browser_status: Verify the configured CDP session and report local window state when available.
# show_browser_window: Bring a local scraping Chrome target on-screen without navigating a website.
# END_MODULE_MAP

from __future__ import annotations

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from mcp_core.transport.cdp_probe import CdpPortState, CdpProbe, held_port_advice


_OFFSCREEN_LIMIT = -10000
_SHOW_LEFT = 80
_SHOW_TOP = 40
_SHOW_MIN_WIDTH = 800
_SHOW_MIN_HEIGHT = 600
_SHOW_FALLBACK_WIDTH = 1280
_SHOW_FALLBACK_HEIGHT = 900


def cdp_unavailable_reason(probe: CdpProbe, host: str, port: int) -> str:
    """Explain why a configured local CDP endpoint cannot be reached."""
    if probe.state is CdpPortState.HELD:
        return held_port_advice(host, port)
    return f"nothing answers on {host}:{port} ({probe.failure})"


def is_off_screen(bounds: Mapping[str, Any]) -> bool:
    """True when the window sits at the off-screen position the launcher uses."""
    left = bounds.get("left")
    top = bounds.get("top")
    if not isinstance(left, (int, float)) or isinstance(left, bool):
        left = 0
    if not isinstance(top, (int, float)) or isinstance(top, bool):
        top = 0
    return left <= _OFFSCREEN_LIMIT or top <= _OFFSCREEN_LIMIT


def window_state(bounds: Mapping[str, Any]) -> str:
    """Name the window state an operator can act on: visible, off-screen, minimized."""
    if bounds.get("windowState") == "minimized":
        return "minimized"
    if is_off_screen(bounds):
        return "off-screen"
    return "visible"


def show_bounds(bounds: Mapping[str, Any]) -> dict[str, int]:
    """Keep a sufficiently large window size or choose a human-usable fallback."""
    width = bounds.get("width")
    height = bounds.get("height")
    if (
        isinstance(width, int)
        and not isinstance(width, bool)
        and isinstance(height, int)
        and not isinstance(height, bool)
        and width >= _SHOW_MIN_WIDTH
        and height >= _SHOW_MIN_HEIGHT
    ):
        return {"left": _SHOW_LEFT, "top": _SHOW_TOP, "width": width, "height": height}
    return {
        "left": _SHOW_LEFT,
        "top": _SHOW_TOP,
        "width": _SHOW_FALLBACK_WIDTH,
        "height": _SHOW_FALLBACK_HEIGHT,
    }


def cdp_endpoint_status(runtime: Any, *, timeout_s: float = 2.0) -> dict[str, Any]:
    """Read local CDP version/target count or report remote endpoint configuration."""
    if runtime._REMOTE_CDP_SESSION is not None:
        return {
            "reachable": None,
            "host": runtime.CDP_HOST,
            "port": runtime.CDP_PORT,
            "version": "remote Browser Run websocket configured",
            "page_targets": None,
            "reason": "use probe_session to verify the authenticated remote websocket",
        }
    probe = runtime._probe_active_cdp(timeout_s=timeout_s)
    report: dict[str, Any] = {
        "reachable": False,
        "host": runtime.CDP_HOST,
        "port": runtime.CDP_PORT,
        "version": None,
        "page_targets": None,
        "reason": None,
    }
    if probe.state is not CdpPortState.READY:
        report["reason"] = cdp_unavailable_reason(probe, runtime.CDP_HOST, runtime.CDP_PORT)
        return report
    report.update(reachable=True, version=probe.version)
    report["page_targets"] = runtime._page_target_count(path="/json/list", timeout_s=timeout_s)
    if report["page_targets"] is None:
        report["reason"] = "the target list could not be read; the version above is live"
    return report


async def browser_status(runtime: Any) -> dict[str, Any]:
    """Report local Chrome state or verify an authenticated remote Browser Run session."""
    if runtime._REMOTE_CDP_SESSION is not None:
        result = await runtime.probe_session(timeout_s=15.0)
        return {
            **result,
            "version": "remote Browser Run",
            "page_targets": None,
            "window": "not available for remote headless browser",
        }
    probe = await runtime.asyncio.to_thread(runtime._probe_active_cdp, timeout_s=3.0)
    report: dict[str, Any] = {
        "reachable": False,
        "host": runtime.CDP_HOST,
        "port": runtime.CDP_PORT,
        "version": None,
        "page_targets": 0,
        "window": "unknown",
        "reason": None,
    }
    if probe.state is not CdpPortState.READY:
        report.update(
            reason=cdp_unavailable_reason(probe, runtime.CDP_HOST, runtime.CDP_PORT),
            port_conflict=probe.state is CdpPortState.HELD,
        )
        return report
    report.update(reachable=True, version=probe.version)

    try:
        targets = runtime._cdp_http_json("/json/list", timeout_s=3.0)
    except runtime._CDP_HTTP_ERRORS as exc:
        report["page_targets"] = None
        report["reason"] = f"the target list could not be read ({type(exc).__name__})"
        return report
    pages = runtime._page_targets(targets)
    report["page_targets"] = len(pages)
    if not pages:
        report["window"] = "no page target"
        return report

    try:
        async with runtime._browser_cdp_channel() as channel:
            info = await channel._send("Browser.getWindowForTarget", {"targetId": pages[0].get("id")})
    except Exception as exc:
        report["window"] = "unknown"
        report["reason"] = runtime.redact_error_text(
            f"the window state could not be read ({type(exc).__name__}: {str(exc)[:80]})"
        )
        return report
    bounds = info.get("bounds", {}) if isinstance(info, dict) else {}
    report["window"] = window_state(bounds)
    report["bounds"] = bounds
    return report


async def show_browser_window(runtime: Any, target_id: str | None = None) -> dict[str, Any]:
    """Bring a local scraping Chrome target on-screen without opening a website."""
    if runtime._REMOTE_CDP_SESSION is not None:
        return {
            "ok": False,
            "reachable": True,
            "reason": "Browser Run is headless and has no local window to show",
        }
    probe = await runtime.asyncio.to_thread(runtime._probe_active_cdp, timeout_s=3.0)
    if probe.state is not CdpPortState.READY:
        held = probe.state is CdpPortState.HELD
        return {
            "ok": False,
            "reachable": False,
            "port_conflict": held,
            "reason": cdp_unavailable_reason(probe, runtime.CDP_HOST, runtime.CDP_PORT),
        }
    if target_id is None:
        try:
            targets = runtime._cdp_http_json("/json/list", timeout_s=3.0)
        except runtime._CDP_HTTP_ERRORS as exc:
            return {
                "ok": False,
                "reachable": True,
                "reason": f"the target list could not be read ({type(exc).__name__})",
            }
        pages = runtime._page_targets(targets)
        if not pages:
            return {
                "ok": False,
                "reachable": True,
                "reason": "the scraping Chrome has no page target to show",
            }
        target_id = pages[0].get("id")

    try:
        async with runtime._browser_cdp_channel() as channel:
            info = await channel._send("Browser.getWindowForTarget", {"targetId": target_id})
            window_id = info["windowId"]
            bounds = info.get("bounds", {}) if isinstance(info, dict) else {}
            on_screen = show_bounds(bounds)
            if bounds.get("windowState") != "minimized":
                await channel._send(
                    "Browser.setWindowBounds", {"windowId": window_id, "bounds": {"windowState": "minimized"}}
                )
            await runtime._move_window_on_screen(channel._send, window_id, bounds, on_screen, force=True)
            await channel._send("Target.activateTarget", {"targetId": target_id})
    except Exception as exc:
        return {
            "ok": False,
            "reachable": True,
            "reason": runtime.redact_error_text(
                f"the window could not be moved ({type(exc).__name__}: {str(exc)[:80]})"
            ),
        }
    return {
        "ok": True,
        "reachable": True,
        "target_id": target_id,
        "window_id": window_id,
        "bounds": on_screen,
    }
