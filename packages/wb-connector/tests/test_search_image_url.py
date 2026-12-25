"""WB product CDN image URLs derived from native SKU identity."""

from wb_connector.parse import _image_url_for_sku


def test_image_url_uses_the_same_basket_route_as_the_product_card() -> None:
    assert _image_url_for_sku(123456789) == (
        "https://basket-09.wbbasket.ru/vol1234/part123456/123456789/images/big/1.webp"
    )


def test_image_url_rejects_missing_or_untrusted_product_ids() -> None:
    for value in (None, "", "not-an-id", True, False, 0, -1):
        assert _image_url_for_sku(value) is None
