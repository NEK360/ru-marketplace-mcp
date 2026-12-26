"""Extract safe product image galleries from Yandex Market's rendered search cards."""

# START_MODULE_CONTRACT
# PURPOSE: Recover product image URLs from rendered Yandex Market SERP cards.
# SCOPE: Pure HTML tag scanning, product-ID association and strict CDN URL validation; no network.
# DEPENDS: Python standard library only.
# LINKS: M-YANDEX; R-COMPARE-IMAGE-URL.
# END_MODULE_CONTRACT
# START_MODULE_MAP
# search_images_by_product_id: Associate rendered card images with their Yandex product IDs.
# merged_image_urls: Keep a bounded, unique list of valid Yandex CDN image URLs.
# attach_images_to_items: Add the image gallery to parsed zone/JSON-LD item rows.
# END_MODULE_MAP

from __future__ import annotations

import html as _html
import re
from typing import Any
from collections.abc import Callable, Iterable
from urllib.parse import urlsplit


_YANDEX_IMAGE_HOSTS = frozenset({"avatars.mds.yandex.net", "avatars.mdst.yandex.net"})
_PRODUCT_CARD_PATH_RE = re.compile(r"/(?:card/[^/]+|product(?:--[^/]+)?)/(\d+)/?$")
_TAG_NAME_RE = re.compile(r"^<\s*(/?)\s*([a-z][a-z0-9:-]*)", re.IGNORECASE)


def _tag_attribute(tag: str, name: str) -> str:
    """Read one quoted or unquoted HTML attribute from a tag already tokenised by _iter_tags."""
    pattern = re.compile(
        r"(?:^|\s)" + re.escape(name) + r"\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))",
        re.IGNORECASE,
    )
    match = pattern.search(tag)
    if not match:
        return ""
    return next((value for value in match.groups() if value is not None), "")


def _product_id_from_card_href(value: str) -> str:
    href = _html.unescape(value).strip()
    if not href:
        return ""
    parsed = urlsplit(href)
    if parsed.scheme and (parsed.scheme.lower() != "https" or parsed.hostname != "market.yandex.ru"):
        return ""
    if parsed.netloc and parsed.hostname != "market.yandex.ru":
        return ""
    match = _PRODUCT_CARD_PATH_RE.search(parsed.path)
    return match.group(1) if match else ""


def _safe_yandex_image_url(value: str) -> str:
    candidate = _html.unescape(value).strip()
    if candidate.startswith("//"):
        candidate = "https:" + candidate
    elif candidate.startswith("http://"):
        candidate = "https://" + candidate[len("http://") :]
    if not candidate or len(candidate) > 2048:
        return ""
    try:
        parsed = urlsplit(candidate)
        port = parsed.port
    except ValueError:
        return ""
    if (
        parsed.scheme != "https"
        or parsed.hostname not in _YANDEX_IMAGE_HOSTS
        or parsed.username
        or parsed.password
        or port
        or not parsed.path
    ):
        return ""
    return candidate


def _best_image_from_img_tag(tag: str) -> str:
    src = _safe_yandex_image_url(_tag_attribute(tag, "src"))
    if src:
        return src
    srcset = _tag_attribute(tag, "srcset")
    candidates: list[tuple[int, str]] = []
    for entry in srcset.split(","):
        parts = entry.strip().split()
        if not parts:
            continue
        url = _safe_yandex_image_url(parts[0])
        if not url:
            continue
        width = 0
        if len(parts) > 1:
            match = re.fullmatch(r"(\d+)w", parts[1])
            if match:
                width = int(match.group(1))
        candidates.append((width, url))
    return max(candidates, key=lambda item: item[0])[1] if candidates else ""


def search_images_by_product_id(
    html: str, iter_tags: Callable[[str], Iterable[str]]
) -> dict[str, list[str]]:
    """Collect up to eight real image URLs for each product linked from a SERP card."""
    images: dict[str, list[str]] = {}
    active_product_id = ""
    for tag in iter_tags(html):
        name_match = _TAG_NAME_RE.match(tag)
        if not name_match:
            continue
        closing, name = name_match.groups()
        name = name.lower()
        if closing:
            if name == "a":
                active_product_id = ""
            continue
        if name == "a":
            active_product_id = _product_id_from_card_href(_tag_attribute(tag, "href"))
            continue
        if name != "img" or not active_product_id:
            continue
        image = _best_image_from_img_tag(tag)
        if not image:
            continue
        bucket = images.setdefault(active_product_id, [])
        if image not in bucket and len(bucket) < 8:
            bucket.append(image)
    return images


def merged_image_urls(primary: str, additional: list[str] | None = None) -> list[str]:
    result: list[str] = []
    for candidate in [primary, *(additional or [])]:
        safe = _safe_yandex_image_url(candidate)
        if safe and safe not in result:
            result.append(safe)
        if len(result) >= 8:
            break
    return result


def attach_images_to_items(
    items: list[dict[str, Any]], dom_images: dict[str, list[str]]
) -> None:
    """Merge DOM card images into zone/JSON-LD rows without losing source order."""
    for item in items:
        product_id = str(item.get("product_id") or "")
        image_urls = merged_image_urls(str(item.get("image") or ""), dom_images.get(product_id))
        if image_urls:
            item["image"] = image_urls[0]
        item["images"] = image_urls

