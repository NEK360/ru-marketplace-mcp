"""WB image URLs from explicit links or the native pics count and CDN route map."""

from wb_connector.models_output import WbCardItem
from wb_connector.parse import _card_item_dict


def test_product_photo_uses_wb_route_map_when_pics_are_confirmed() -> None:
    raw = {"id": 123456789, "pics": 21}
    item = WbCardItem(**_card_item_dict(raw))
    assert item.image_url == (
        "https://basket-09.wbbasket.ru/vol1234/part123456/123456789/images/big/1.webp"
    )


def test_product_photo_does_not_get_derived_without_a_confirmed_picture() -> None:
    for raw in (
        {"id": 123456789, "pics": 0},
        {"id": 123456789},
        {"id": 123456789, "pics": None},
        {"id": None, "pics": 21},
    ):
        item = WbCardItem(**_card_item_dict(raw))
        assert item.image_url == ""


def test_explicit_unsigned_wb_cdn_url_is_preserved() -> None:
    url = "https://basket-48.wbbasket.ru/vol15175/part151757/1517577386/images/big/1.webp"
    item = WbCardItem(**_card_item_dict({"id": 1517577386, "pics": 21, "imageUrl": url}))
    assert item.image_url == url


def test_product_photo_rejects_signed_and_untrusted_urls() -> None:
    base = "https://basket-01.wbbasket.ru/vol123/part123/123/images/big/1.webp"
    for value in (
        base + "?token=abc",
        base + "?X-Amz-Signature=abc",
        "http://basket-01.wbbasket.ru/photo.jpg",
        "https://evil.example/photo.jpg",
        "https://user:pass@basket-01.wbbasket.ru/photo.jpg",
        "data:image/png;base64,AAAA",
        "/relative/photo.jpg",
    ):
        assert WbCardItem(nm_id=123, image_url=value).image_url == ""


def test_missing_wb_image_is_empty_and_never_derived_without_pics() -> None:
    item = WbCardItem(nm_id=123)
    assert item.image_url == ""
