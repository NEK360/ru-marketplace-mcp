"""WB image URLs must be explicitly supplied and belong to WB image hosts."""

from wb_connector.models_output import WbCardItem


def test_product_photo_accepts_unsigned_wb_cdn_url() -> None:
    url = "https://basket-48.wbbasket.ru/vol15175/part151757/1517577386/images/big/1.webp"
    assert WbCardItem(nm_id=1517577386, image_url=url).image_url == url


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


def test_missing_wb_image_is_empty_and_never_derived_from_nm_id() -> None:
    item = WbCardItem(nm_id=123)
    assert item.image_url == ""
