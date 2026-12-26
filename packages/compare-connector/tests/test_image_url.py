"""Captured search data reaches compare offers without fetching an image."""
# START_MODULE_CONTRACT
# PURPOSE: Prove fixture-backed images, empty unsupported sources and URL restrictions.
# SCOPE: Real search parsers and compare_prices; only native search I/O is replaced.
# DEPENDS: Native connector parsers/models; compare_connector; mcp_core.domtest; pytest.
# LINKS: M-COMPARE; R-COMPARE-IMAGE-URL; R-OFFLINE; R-FIXTURES.
# END_MODULE_CONTRACT
# START_MODULE_MAP
# _fixture: Locate a committed source capture.
# _ozon_tile: Decode the first captured composer tile.
# _native_response: Run captured payloads through native search parsers and models.
# _compare: Replace only native search I/O and call the real public compare tool.
# test_citilink_image_extractor_skips_nonempty_placeholder_before_product_photo: Skip placeholder CDN paths in the primary tile image slot.
# test_fixture_image_reaches_compare_offer: Pin each supported source's captured image.
# test_unsupported_source_image_stays_empty: Never derive an image without usable evidence.
# test_wildberries_pics_image_reaches_compare_offer: Prove WB pics metadata reaches a compare offer.
# test_image_url_is_additive_and_empty_by_default: Pin the new field's default and type.
# test_url_policy_on_a_captured_tile: Mutate only the image URL to exercise safety policy.
# test_malformed_image_payload_stays_empty: Malformed optional image data cannot lose an offer.
# test_a_lazy_load_placeholder_is_not_an_image_url: A data: or relative placeholder never reaches a connector item.
# test_taobao_extractor_does_not_use_search_page_as_missing_product_photo: An empty image never resolves to the current page URL.
# END_MODULE_MAP

from __future__ import annotations

import importlib
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from compare_connector import server
from compare_connector.models_output import MarketOffer
from mcp_core.domtest import JsdomUnavailable, run_extractor

PACKAGES = Path(__file__).resolve().parents[2]

# Capture-derived primary image URLs, not independently generated URL schemes.
IMAGES = {
    "yandex_market": "https://avatars.mds.yandex.net/get-mpic/20177992/2a0000019f4b6ab4996bbc6ba7aba562f292/orig",
    "ozon": "https://ir.ozone.ru/s3/multimedia-1-w/11637109436.jpg",
    "megamarket": "https://main-cdn.sbermegamarket.ru/mid9/hlr-system/52/85/64/40/14/29/100026555148b0.jpg",
    "dns": "https://c.dns-shop.ru/thumb/st1/fit/200/200/x/y.jpg",
    "citilink": "https://cdn.citilink.ru/8-wsqkU2Rf7TbdqJjh-YOOB01c_4tWo85jnA-CNoHYQ/resizing_type:fit/gravity:sm/width:220/height:220/plain/product-images/31d27880-b8fa-4768-995d-449ffec3e6f1.jpg",
    "aliexpress": "https://ae-pic-a1.aliexpress-media.com/kf/S61b215d5d8a64b93875260ec37039dee2.jpg_480x480.jpg",
}


# START_BLOCK_IMAGE_TESTS
def _fixture(source: str, name: str) -> Path:
    return PACKAGES / f"{source.replace('_', '-')}-connector" / "tests" / "fixtures" / name


def _ozon_tile() -> dict:
    payload = json.loads(_fixture("ozon", "search_composer_live.json").read_text(encoding="utf-8"))
    grid = next(value for key, value in payload["widgetStates"].items() if key.startswith("tileGridDesktop-"))
    return json.loads(grid)["items"][0]


def _native_response(source: str):
    package = {"wildberries": "wb", "yandex_market": "yandex"}.get(source, source)
    native = importlib.import_module(f"{package}_connector.server")
    models = importlib.import_module(f"{package}_connector.models_output")
    if source == "yandex_market":
        html = _fixture(package, "search_washer.html").read_text(encoding="utf-8")
        items = native.ssr.parse_search(html)["items"]
        return "yandex_search", models.YandexSearchResponse(items=[native._to_product(items[0])])
    if source == "ozon":
        return "ozon_search", models.OzonSearchResponse(items=[native._parse_search_tile(_ozon_tile())])
    if source == "megamarket":
        payload = json.loads(_fixture(package, "search_live.json").read_text(encoding="utf-8"))
        items, _, _ = native._parse_items(payload)
        return "megamarket_search", models.MegamarketSearchResponse(items=items[:1])
    if source == "avito":
        payload = json.loads(_fixture(package, "js_items_live.json").read_text(encoding="utf-8"))
        items, _ = native._parse_search_items(payload)
        return "avito_search", models.AvitoSearchResponse(items=items[:1])
    if source == "wildberries":
        payload = json.loads(_fixture(package, "search_v9_live.json").read_text(encoding="utf-8"))
        return "wb_search", models.WbSearchResponse(items=[native._card_item_dict(payload["products"][0])])
    if source == "regard":
        payload = json.loads(_fixture(package, "search_ryzen_live.json").read_text(encoding="utf-8"))
        items = native.parser.parse_search_payload(payload)["items"]
        return "regard_search", models.RegardSearchResponse(items=items[:1])
    if source == "compday":
        html = _fixture(package, "search_9700x.html").read_text(encoding="utf-8")
        items = native.parser.parse_search(html)["items"]
        return "compday_search", models.CompdaySearchResponse(items=items[:1])
    if source == "bit28":
        html = _fixture(package, "search_9700x.html").read_text(encoding="utf-8")
        items = native.parser.parse_search(html)["items"]
        return "bit28_search", models.Bit28SearchResponse(items=items[:1])
    if source == "mvideo":
        ids = native.parser.parse_search_ids(
            json.loads(_fixture(package, "search_ids.json").read_text(encoding="utf-8"))
        )[1]
        details = json.loads(_fixture(package, "details_list.json").read_text(encoding="utf-8"))
        pmap = native.parser.parse_prices_map(json.loads(_fixture(package, "prices.json").read_text(encoding="utf-8")))
        items, _ = native.parser.parse_search_items(
            ids, details, pmap, site_base=native.SITE_BASE, hosts=native.ALLOWED_HOSTS
        )
        return "mvideo_search", models.MvideoSearchResponse(items=items[:1])
    if source == "eldorado":
        raw = _fixture(package, "search_data.json").read_text(encoding="utf-8")
        items = native.parser.parse_search_payload(raw, site_base=native.SITE_BASE, hosts=native.ALLOWED_HOSTS)["items"]
        return "eldorado_search", models.EldoradoSearchResponse(items=items[:1])
    if source == "priceru":
        payload = json.loads(_fixture(package, "search_dyson_live.json").read_text(encoding="utf-8"))
        items, _total, _warnings = native.parser.parse_search_payload(payload)
        return "priceru_search", models.PriceRuSearchResponse(items=items[:1])
    if source == "youla":
        payload = json.loads(_fixture(package, "search_laptop_live.json").read_text(encoding="utf-8"))
        items, *_ = native.parser.parse_search_payload(payload)
        return "youla_search", models.YoulaSearchResponse(items=items[:1])
    if source == "kns":
        html = _fixture(package, "search_i5_14600k.html").read_text(encoding="utf-8")
        items = native.parser.parse_search(html)["items"]
        return "kns_search", models.KnsSearchResponse(items=items[:1])
    if source == "nix":
        payload = json.loads(_fixture(package, "search_i5_14600k.json").read_text(encoding="utf-8"))
        items = native.parser.parse_search_payload(payload)["items"]
        return "nix_search", models.NixSearchResponse(items=items[:1])
    if source == "vkusvill":
        html = _fixture(package, "search_milk.html").read_text(encoding="utf-8")
        items = native.parser.parse_search(html)["items"]
        return "vkusvill_search", models.VkusvillSearchResponse(items=items[:1])
    if source == "globus":
        html = _fixture(package, "search_milk_live.html").read_text(encoding="utf-8")
        items = native.parser.parse_search_html(html)[0]
        return "globus_search", models.GlobusSearchResponse(items=items[:1])
    if source == "magnit":
        payload = json.loads(_fixture(package, "search_milk.json").read_text(encoding="utf-8"))
        items = native.parser.parse_search(payload, store_code="992301")["items"]
        return "magnit_search", models.MagnitSearchResponse(items=items[:1])
    if source == "lenta":
        payload = json.loads(_fixture(package, "search_milk.json").read_text(encoding="utf-8"))
        items = native.parser.parse_search(payload)["items"]
        return "lenta_search", models.LentaSearchResponse(items=items[:1])
    if source == "auchan":
        payload = json.loads(_fixture(package, "search_milk_live.json").read_text(encoding="utf-8"))
        items = native.parser.parse_search_payload(payload)["items"]
        return "auchan_search", models.AuchanSearchResponse(items=items[:1])
    if source == "metro":
        payload = json.loads(_fixture(package, "search_milk_live.json").read_text(encoding="utf-8"))
        items = native.parser.parse_search_payload(payload)["items"]
        return "metro_search", models.MetroSearchResponse(items=items[:1])
    if source == "pyaterochka":
        payload = json.loads(_fixture(package, "search_milk.json").read_text(encoding="utf-8"))
        items = native.parser.parse_search_products(payload, limit=5)
        return "pyaterochka_search", models.PyaterochkaSearchResponse(items=items[:1])
    if source == "perekrestok":
        payload = json.loads(_fixture(package, "search_coffee.json").read_text(encoding="utf-8"))
        items, _ = native.parser.parse_search_feed(payload, limit=5)
        return "perekrestok_search", models.PerekrestokSearchResponse(items=items[:1])
    if source == "av":
        payload = json.loads(_fixture(package, "search_milk.json").read_text(encoding="utf-8"))
        resp, _ = native.parser.parse_search_payload(payload, query="молоко", page=1, sort="relevance", tier="cdp")
        return "av_search", resp.model_copy(update={"items": resp.items[:1]})
    if source == "dixy":
        payload = json.loads(_fixture(package, "search_milk.json").read_text(encoding="utf-8"))
        resp, _ = native.parser.parse_search_payload(payload, query="молоко", page=1, tier="cdp")
        return "dixy_search", resp.model_copy(update={"items": resp.items[:1]})
    if source == "lavka":
        payload = json.loads(_fixture(package, "search_milk.json").read_text(encoding="utf-8"))
        items, _, _ = native.parser.parse_search_response(payload, limit=5)
        return "lavka_search", models.LavkaSearchResponse(items=items[:1])
    if source == "yandex_eda":
        payload = json.loads(_fixture(package, "search_milk.json").read_text(encoding="utf-8"))
        items, *_ = native.parser.parse_fts_search_response(payload, limit=5)
        return "yandex_eda_search", models.YandexEdaSearchResponse(items=items[:1])
    if source == "uteka":
        html = _fixture(package, "search_ibuprofen400_live.html").read_text(encoding="utf-8")
        items = native.parser.parse_search_html(html)[0]
        return "uteka_search", models.UtekaSearchResponse(items=items[:1])
    if source == "zdravcity":
        html = _fixture(package, "search_ibuprofen400_live.html").read_text(encoding="utf-8")
        items = native.parser.parse_search_html(html)[0]
        return "zdravcity_search", models.ZdravcitySearchResponse(items=items[:1])
    if source == "eapteka":
        html = _fixture(package, "search_ibuprofen400_live.html").read_text(encoding="utf-8")
        items = native.parser.parse_search_html(html)[0]
        return "eapteka_search", models.EaptekaSearchResponse(items=items[:1])
    if source == "apteka":
        try:
            payload = run_extractor(
                native._SEARCH_EXTRACT_JS,
                _fixture(package, "search_grid_live.html"),
                page_url="https://apteka.ru/search/?q=ibuprofen",
            )
        except JsdomUnavailable as exc:
            pytest.skip(str(exc))
        items = native.extract.search_items_from_payload(payload)[0]
        return "apteka_search", models.AptekaSearchResponse(items=items[:1])
    if source == "chitaigorod":
        payload = json.loads(_fixture(package, "search_master_live.json").read_text(encoding="utf-8"))
        items = native.parser.parse_search_payload(payload)["items"]
        return "chitaigorod_search", models.ChitaigorodSearchResponse(items=items[:1])
    if source == "petrovich":
        payload = json.loads(_fixture(package, "search_makita_live.json").read_text(encoding="utf-8"))
        items = native.parser.parse_search_payload(payload)["items"]
        return "petrovich_search", models.PetrovichSearchResponse(items=items[:1])
    if source == "goldapple":
        payload = json.loads(_fixture(package, "search_vivienne.json").read_text(encoding="utf-8"))
        items = native.parser.parse_search_payload(payload, query="vivienne")[0]
        return "goldapple_search", models.GoldappleSearchResponse(items=items[:1])
    if source == "domlenta":
        payload = json.loads(_fixture(package, "search_drill_live.json").read_text(encoding="utf-8"))
        items = native.parser.parse_search_payload(payload)["items"]
        return "domlenta_search", models.DomlentaSearchResponse(items=items[:1])
    if source == "baucenter":
        html = _fixture(package, "search_drill_live.html").read_text(encoding="utf-8")
        items = native.parser.parse_search_html(html)["items"]
        return "baucenter_search", models.BaucenterSearchResponse(items=items[:1])
    if source == "maxidom":
        html = _fixture(package, "search_drill_live.html").read_text(encoding="utf-8")
        items = native.parser.parse_search_html(html)["items"]
        return "maxidom_search", models.MaxidomSearchResponse(items=items[:1])
    if source == "lemanapro":
        try:
            payload = run_extractor(
                native._SEARCH_EXTRACT_JS,
                _fixture(package, "search_drill_live.html"),
                page_url="https://lemanapro.ru/search/?q=shurupovert",
            )
        except JsdomUnavailable as exc:
            pytest.skip(str(exc))
        items = native.extract.parse_search_payload(payload)["items"]
        return "lemanapro_search", models.LemanaproSearchResponse(items=items[:1])
    if source == "plati":
        payload = json.loads(_fixture(package, "search_cyberpunk_live.json").read_text(encoding="utf-8"))
        items = native.parser.parse_search_payload(payload)["items"]
        return "plati_search", models.PlatiSearchResponse(items=items[:1])
    if source == "ggsel":
        payload = json.loads(_fixture(package, "search_cyberpunk_live.json").read_text(encoding="utf-8"))
        items = native.parser.parse_search_payload(payload, requested_currency="RUB")["items"]
        return "ggsel_search", models.GgselSearchResponse(items=items[:1])
    if source == "wmcentre":
        html = _fixture(package, "search_cyberpunk_live.html").read_text(encoding="utf-8")
        items = native.parser.parse_search_html(html)["items"]
        return "wmcentre_search", models.WmcentreSearchResponse(items=items[:1])
    if source == "funpay":
        html = _fixture(package, "lots_steam_keys.html").read_text(encoding="utf-8")
        items, *_ = native.parser.parse_section_page(html, section_id=1008, section_type="lots")
        return "funpay_search", models.FunpaySearchResponse(items=items[:1])
    if source == "playerok":
        payload = json.loads(_fixture(package, "search_minecraft_live.json").read_text(encoding="utf-8"))
        items, *_ = native.parser.parse_search_payload(payload)
        return "playerok_search", models.PlayerokSearchResponse(items=items[:1])
    filename = "search_grid_live.html" if source in {"lamoda", "taobao"} else "search_grid.html"
    page_url = {
        "dns": "https://www.dns-shop.ru/search/?q=ноутбук",
        "citilink": "https://www.citilink.ru/catalog/noutbuki/",
        "aliexpress": "https://aliexpress.ru/wholesale?SearchText=realme%20watch",
        "lamoda": "https://www.lamoda.ru/catalogsearch/result/?q=кроссовки",
        "taobao": "https://s.taobao.com/search?q=连衣裙",
        "onlinetrade": "https://www.onlinetrade.ru/sitesearch.html?query=Intel+Core+i5-14600K",
        "vseinstrumenti": "https://www.vseinstrumenti.ru/search/?what=shurupovert",
    }[source]
    try:
        payload = run_extractor(native._SEARCH_EXTRACT_JS, _fixture(package, filename), page_url=page_url)
    except JsdomUnavailable as exc:
        pytest.skip(str(exc))
    parser = native._item_from_payload if source == "aliexpress" else native._search_item_from_tile
    class_name = {
        "dns": "DnsSearchResponse",
        "citilink": "CitilinkSearchResponse",
        "aliexpress": "AliSearchResponse",
        "lamoda": "LamodaSearchResponse",
        "taobao": "TaobaoSearchResponse",
        "onlinetrade": "OnlinetradeSearchResponse",
        "vseinstrumenti": "VseinstrumentiSearchResponse",
    }[source]
    response_type = getattr(models, class_name)
    return f"{source}_search", response_type(items=[parser(payload["items"][0])])


async def _compare(monkeypatch, source, tool, response):
    async def search(**kwargs):
        return response

    # The sole I/O fake: preserve the real parser, typed response, adapter and ranking.
    monkeypatch.setitem(server.SOURCES, source, SimpleNamespace(**{tool: search}))
    monkeypatch.delenv("MARKETPLACE_SOURCES", raising=False)
    return await server.compare_prices("product", sources=[source])


@pytest.mark.req("R-COMPARE-IMAGE-URL")
@pytest.mark.parametrize("source", IMAGES)
async def test_fixture_image_reaches_compare_offer(monkeypatch, source):
    tool, response = _native_response(source)
    result = await _compare(monkeypatch, source, tool, response)

    assert len(result.offers) == 1
    assert result.offers[0].model_dump().get("image_url") == IMAGES[source]
    if source == "yandex_market":
        assert result.offers[0].images
        assert result.offers[0].images[0] == result.offers[0].image_url


@pytest.mark.req("R-COMPARE-IMAGE-URL")
@pytest.mark.parametrize("source", ["avito", "taobao", "lamoda"])
async def test_unsupported_source_image_stays_empty(monkeypatch, source):
    tool, response = _native_response(source)
    result = await _compare(monkeypatch, source, tool, response)

    assert len(result.offers) == 1
    assert result.offers[0].model_dump().get("image_url") == ""


@pytest.mark.req("R-COMPARE-IMAGE-URL")
async def test_wildberries_pics_image_reaches_compare_offer(monkeypatch):
    tool, response = _native_response("wildberries")
    result = await _compare(monkeypatch, "wildberries", tool, response)

    assert len(result.offers) == 1
    assert result.offers[0].image_url == (
        "https://basket-45.wbbasket.ru/vol12804/part1280469/1280469586/images/big/1.webp"
    )


@pytest.mark.req("R-COMPARE-IMAGE-URL")
def test_image_url_is_additive_and_empty_by_default():
    offer = MarketOffer()
    assert offer.model_dump().get("image_url") == ""
    assert MarketOffer.model_json_schema()["properties"]["image_url"]["type"] == "string"


@pytest.mark.req("R-COMPARE-IMAGE-URL")
@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (IMAGES["ozon"].removeprefix("https:"), IMAGES["ozon"]),
        (IMAGES["ozon"] + "?width=200", IMAGES["ozon"] + "?width=200"),
        (IMAGES["ozon"] + "?signature=abc", ""),
        (IMAGES["ozon"] + "?X-Amz-Signature=abc", ""),
        (IMAGES["ozon"] + "?token=abc", ""),
        (IMAGES["ozon"] + "?expires=1790000000", ""),
        ("data:image/jpeg;base64,AA==", ""),
        ("/photo.jpg", ""),
        ("https:///photo.jpg", ""),
    ],
)
async def test_url_policy_on_a_captured_tile(monkeypatch, url, expected):
    # A focused mutation of the captured URL, not invented source markup.
    native = importlib.import_module("ozon_connector.server")
    models = importlib.import_module("ozon_connector.models_output")
    tile = _ozon_tile()
    tile["tileImage"]["items"][0]["image"]["link"] = url
    response = models.OzonSearchResponse(items=[native._parse_search_tile(tile)])
    result = await _compare(monkeypatch, "ozon", "ozon_search", response)

    assert len(result.offers) == 1
    assert result.offers[0].model_dump().get("image_url") == expected


@pytest.mark.req("R-COMPARE-IMAGE-URL")
@pytest.mark.parametrize("image", [None, [], {"items": None}, {"items": [None]}, {"items": [{"image": []}]}])
async def test_malformed_image_payload_stays_empty(monkeypatch, image):
    native = importlib.import_module("ozon_connector.server")
    models = importlib.import_module("ozon_connector.models_output")
    tile = _ozon_tile()
    tile["tileImage"] = image
    response = models.OzonSearchResponse(items=[native._parse_search_tile(tile)])
    result = await _compare(monkeypatch, "ozon", "ozon_search", response)

    assert len(result.offers) == 1
    assert result.offers[0].model_dump().get("image_url") == ""


# END_BLOCK_IMAGE_TESTS


@pytest.mark.req("R-COMPARE-IMAGE-URL")
@pytest.mark.parametrize("source", ["dns", "aliexpress"])
@pytest.mark.parametrize("placeholder", ["data:image/gif;base64,R0lGODlhAQABAAAAACw=", "/img/blank.gif", ""])
def test_a_lazy_load_placeholder_is_not_an_image_url(source, placeholder):
    """R-COMPARE-IMAGE-URL: the connector's own search item keeps only an http(s) or scheme-relative URL."""
    native = importlib.import_module(f"{source}_connector.server")
    page_url = {
        "dns": "https://www.dns-shop.ru/search/?q=ноутбук",
        "aliexpress": "https://aliexpress.ru/wholesale?SearchText=realme%20watch",
    }[source]
    try:
        payload = run_extractor(native._SEARCH_EXTRACT_JS, _fixture(source, "search_grid.html"), page_url=page_url)
    except JsdomUnavailable as exc:
        pytest.skip(str(exc))
    tile = dict(payload["items"][0], image_url=placeholder)
    parser = native._item_from_payload if source == "aliexpress" else native._search_item_from_tile
    assert parser(tile).image_url == ""


@pytest.mark.req("R-COMPARE-IMAGE-URL")
@pytest.mark.parametrize(
    ("source", "tool", "model_module", "response_type", "item_type", "item_fields", "image_url"),
    [
        (
            "avito",
            "avito_search",
            "avito_connector.models_output",
            "AvitoSearchResponse",
            "AvitoSearchItemOut",
            {
                "item_id": 1234567890,
                "title": "Наушники Sony",
                "price_rub": 15000,
                "url": "https://www.avito.ru/item_1234567890",
            },
            "https://img.avito.st/primary.jpg",
        ),
        (
            "taobao",
            "taobao_search",
            "taobao_connector.models_output",
            "TaobaoSearchResponse",
            "TaobaoSearchItemOut",
            {
                "item_id": "123456789012",
                "title": "Headphones",
                "price_cny": 500,
                "url": "https://item.taobao.com/item.htm?id=123456789012",
            },
            "https://img.alicdn.com/product/primary.jpg",
        ),
        (
            "lamoda",
            "lamoda_search",
            "lamoda_connector.models_output",
            "LamodaSearchResponse",
            "LamodaSearchItemOut",
            {
                "sku": "MP002XM1RMM3",
                "title": "Кроссовки",
                "price_rub": 5000,
                "url": "https://www.lamoda.ru/p/mp002xm1rmm3/",
            },
            "https://a.lmcdn.ru/product/primary.jpg",
        ),
        (
            "citilink",
            "citilink_search",
            "citilink_connector.models_output",
            "CitilinkSearchResponse",
            "CitilinkSearchItemOut",
            {
                "product_id": "5f4dcc3b5aa764d61d8327de",
                "title": "Ноутбук",
                "price_rub": 50000,
                "url": "https://www.citilink.ru/product/5f4dcc3b5aa764d61d8327de/",
            },
            "https://cdn.citilink.ru/product/primary.jpg",
        ),
        (
            "nix",
            "nix_search",
            "nix_connector.models_output",
            "NixSearchResponse",
            "NixProduct",
            {
                "good_id": "756942",
                "title": "Intel CPU",
                "price_rub": 28509,
                "in_stock": True,
                "url": "https://www.nix.ru/autocatalog/intel/CPU_756942.html",
            },
            "https://static.nix.ru/images/products/756942.jpg",
        ),
    ],
)
async def test_new_native_connector_photo_reaches_compare_offer(
    monkeypatch, source, tool, model_module, response_type, item_type, item_fields, image_url
):
    """The new native image field survives the source model, adapter and compare response."""
    module = importlib.import_module(model_module)
    item = getattr(module, item_type)(**{**item_fields, "image_url": image_url})
    response_cls = getattr(module, response_type)
    response = response_cls(items=[item])
    result = await _compare(monkeypatch, source, tool, response)

    assert len(result.offers) == 1
    assert result.offers[0].image_url == image_url


@pytest.mark.req("R-COMPARE-IMAGE-URL")
def test_taobao_image_extractor_skips_empty_hidden_image(tmp_path):
    native = importlib.import_module("taobao_connector.server")
    html = _fixture("taobao", "search_grid_live.html").read_text(encoding="utf-8")
    html = html.replace(
        '<img src="" height="240" width="240" class="mainPic--Ds3X7I8z">',
        '<img src="https://img.alicdn.com/product/placeholder.gif" data-src="https://img.alicdn.com/product/placeholder.gif" data-original-src="https://img.alicdn.com/product/primary.jpg" height="240" width="240" class="mainPic--Ds3X7I8z">',
        1,
    )
    html_path = tmp_path / "taobao-search-grid.html"
    html_path.write_text(html, encoding="utf-8")
    try:
        payload = run_extractor(
            native._SEARCH_EXTRACT_JS, html_path, page_url="https://s.taobao.com/search?q=headphones"
        )
    except JsdomUnavailable as exc:
        pytest.skip(str(exc))
    assert payload["items"][0]["image_url"] == "https://img.alicdn.com/product/primary.jpg"


@pytest.mark.req("R-COMPARE-IMAGE-URL")
def test_lamoda_image_extractor_skips_empty_lazy_placeholder(tmp_path):
    native = importlib.import_module("lamoda_connector.server")
    html = _fixture("lamoda", "search_grid_live.html").read_text(encoding="utf-8")
    html, replacements = re.subn(
        r'<img(?=[^>]*class="[^"]*\bx-product-card__pic-img\b[^"]*")[^>]*>',
        lambda match: match.group(0).replace(
            'src=""',
            'data-src="https://a.lmcdn.ru/img/blank.gif" '
            'data-original-src="https://a.lmcdn.ru/product/primary.jpg" '
            'src="https://a.lmcdn.ru/img/blank.gif"',
            1,
        ),
        html,
        count=1,
    )
    assert replacements == 1 and 'data-original-src="https://a.lmcdn.ru/product/primary.jpg"' in html
    html_path = tmp_path / "lamoda-search-grid.html"
    html_path.write_text(html, encoding="utf-8")
    try:
        payload = run_extractor(
            native._SEARCH_EXTRACT_JS,
            html_path,
            page_url="https://www.lamoda.ru/catalogsearch/result/?q=кроссовки",
        )
    except JsdomUnavailable as exc:
        pytest.skip(str(exc))
    assert payload["items"][0]["image_url"] == "https://a.lmcdn.ru/product/primary.jpg"


@pytest.mark.req("R-COMPARE-IMAGE-URL")
def test_citilink_image_extractor_skips_nonempty_placeholder_before_product_photo(tmp_path):
    native = importlib.import_module("citilink_connector.server")
    image_url = IMAGES["citilink"]
    html = _fixture("citilink", "search_grid.html").read_text(encoding="utf-8")
    html = html.replace(
        f'<img src="{image_url}"',
        f'<img src="https://cdn.citilink.ru/assets/blank.gif" data-src="https://cdn.citilink.ru/assets/blank.gif" data-original-src="{image_url}"',
        1,
    )
    html_path = tmp_path / "citilink-search-grid.html"
    html_path.write_text(html, encoding="utf-8")
    try:
        payload = run_extractor(
            native._SEARCH_EXTRACT_JS,
            html_path,
            page_url="https://www.citilink.ru/search/?text=Samsung%20870%20EVO",
        )
    except JsdomUnavailable as exc:
        pytest.skip(str(exc))
    assert payload["items"][0]["image_url"] == image_url


@pytest.mark.req("R-COMPARE-IMAGE-URL")
async def test_avito_compare_enriches_only_a_bounded_prefix_with_native_card_photos(monkeypatch):
    import asyncio

    adapters = importlib.import_module("compare_connector.adapters")
    original_wait_for = asyncio.wait_for
    timeouts = []

    async def tracked_wait_for(awaitable, timeout):
        timeouts.append(timeout)
        return await original_wait_for(awaitable, timeout=timeout)

    monkeypatch.setattr(adapters.asyncio, "wait_for", tracked_wait_for)
    photo_url = "https://90.img.avito.st/1/1/photo_640x480.jpg"
    calls = []

    class FakeAvito:
        async def avito_search(self, **kwargs):
            items = [
                SimpleNamespace(
                    item_id=1234567890 + index,
                    title=f"Объявление {index}",
                    seller_name="",
                    price_rub=15000 + index,
                    url=f"https://www.avito.ru/moskva/category/item_{1234567890 + index}",
                    image_url=None,
                )
                for index in range(5)
            ]
            return SimpleNamespace(items=items, location_id="637640")

        async def avito_card(self, *, item_id_or_url, photos):
            calls.append((item_id_or_url, photos))
            return SimpleNamespace(image_url=photo_url)

    monkeypatch.setitem(server.SOURCES, "avito", FakeAvito())
    offers = await server._search_avito("наушники", 5)

    assert len(offers) == 5
    assert [offer.image_url for offer in offers[:3]] == [photo_url, photo_url, photo_url]
    assert [offer.image_url for offer in offers[3:]] == ["", ""]
    assert len(calls) == 3
    assert all(photos == 0 for _, photos in calls)
    assert timeouts == [8.0, 8.0, 8.0]


@pytest.mark.req("R-COMPARE-IMAGE-URL")
async def test_avito_photo_enrichment_failure_does_not_drop_the_offer(monkeypatch):
    class FakeAvito:
        async def avito_search(self, **kwargs):
            return SimpleNamespace(
                items=[
                    SimpleNamespace(
                        item_id=1234567890,
                        title="Объявление без фото",
                        seller_name="",
                        price_rub=15000,
                        url="https://www.avito.ru/moskva/category/item_1234567890",
                        image_url=None,
                    )
                ],
                location_id="637640",
            )

        async def avito_card(self, **kwargs):
            raise RuntimeError("listing page is currently unavailable")

    monkeypatch.setitem(server.SOURCES, "avito", FakeAvito())
    offers = await server._search_avito("наушники", 5)

    assert len(offers) == 1
    assert offers[0].image_url == ""


@pytest.mark.req("R-COMPARE-IMAGE-URL")
async def test_avito_enrichment_rejects_signed_gallery_urls(monkeypatch):
    class FakeAvito:
        async def avito_search(self, **kwargs):
            return SimpleNamespace(
                items=[
                    SimpleNamespace(
                        item_id=1234567890,
                        title="Объявление",
                        seller_name="",
                        price_rub=15000,
                        url="https://www.avito.ru/moskva/category/item_1234567890",
                        image_url=None,
                    )
                ],
                location_id="637640",
            )

        async def avito_card(self, **kwargs):
            return SimpleNamespace(image_url="https://90.img.avito.st/photo.jpg?token=short-lived")

    monkeypatch.setitem(server.SOURCES, "avito", FakeAvito())
    offers = await server._search_avito("наушники", 5)

    assert len(offers) == 1
    assert offers[0].image_url == ""


@pytest.mark.req("R-COMPARE-IMAGE-URL")
def test_taobao_extractor_does_not_use_search_page_as_missing_product_photo(tmp_path):
    native = importlib.import_module("taobao_connector.server")
    html = _fixture("taobao", "search_grid_live.html").read_text(encoding="utf-8")
    # Remove product-photo sources but leave the item tile and its canonical anchor.
    html = re.sub(r"<(img|source)\b[^>]*>", r"<\1>", html, flags=re.IGNORECASE)
    html_path = tmp_path / "taobao-search-without-image.html"
    html_path.write_text(html, encoding="utf-8")
    try:
        payload = run_extractor(
            native._SEARCH_EXTRACT_JS, html_path, page_url="https://s.taobao.com/search?q=headphones"
        )
    except JsdomUnavailable as exc:
        pytest.skip(str(exc))
    assert payload["items"][0]["image_url"] is None
