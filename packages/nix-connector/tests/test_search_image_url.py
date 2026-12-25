"""NIX FastSearch product thumbnail extraction from the native row HTML."""

from nix_connector import parser


def test_search_row_extracts_nix_hosted_thumbnail() -> None:
    row = (
        '<a class="t" href="/autocatalog/intel/CPU_756942.html">Intel CPU</a>'
        '<img src="https://static.nix.ru/images/products/756942.jpg">'
        '<td class="cell-half-price">28 509 руб.</td>'
        '<span id="sup_1">ЕСТЬ</span>'
    )
    result = parser._parse_search_row(row)
    assert result is not None
    assert result["image_url"] == "https://static.nix.ru/images/products/756942.jpg"


def test_search_row_does_not_expose_external_thumbnail_hosts() -> None:
    row = (
        '<a class="t" href="/autocatalog/intel/CPU_756942.html">Intel CPU</a>'
        '<img src="https://evil.example/track.jpg">'
        '<td class="cell-half-price">28 509 руб.</td>'
    )
    result = parser._parse_search_row(row)
    assert result is not None
    assert result["image_url"] is None


def test_search_row_prefers_lazy_image_over_empty_placeholder() -> None:
    row = (
        '<a class="t" href="/autocatalog/intel/CPU_756942.html">Intel CPU</a>'
        '<img src="data:image/gif;base64,AA==" data-src="https://static.nix.ru/images/products/756942.jpg">'
        '<td class="cell-half-price">28 509 руб.</td>'
    )
    result = parser._parse_search_row(row)
    assert result is not None
    assert result["image_url"] == "https://static.nix.ru/images/products/756942.jpg"


def test_search_row_skips_first_placeholder_and_uses_next_product_image() -> None:
    row = (
        '<a class="t" href="/autocatalog/intel/CPU_756942.html">Intel CPU</a>'
        '<img src="https://static.nix.ru/images/blank.gif">'
        '<source srcset="https://static.nix.ru/images/products/756942.webp 1x, '
        'https://static.nix.ru/images/products/756942@2x.webp 2x">'
        '<td class="cell-half-price">28 509 руб.</td>'
    )
    result = parser._parse_search_row(row)
    assert result is not None
    assert result["image_url"] == "https://static.nix.ru/images/products/756942.webp"


def test_search_row_ignores_placeholder_and_data_uri_images() -> None:
    row = (
        '<a class="t" href="/autocatalog/intel/CPU_756942.html">Intel CPU</a>'
        '<img src="data:image/gif;base64,AA==">'
        '<img src="https://static.nix.ru/images/placeholder.jpg">'
        '<td class="cell-half-price">28 509 руб.</td>'
    )
    result = parser._parse_search_row(row)
    assert result is not None
    assert result["image_url"] is None


def test_search_row_supports_data_original_src() -> None:
    row = (
        '<a class="t" href="/autocatalog/intel/CPU_756942.html">Intel CPU</a>'
        '<img src="" data-original-src="https://static.nix.ru/images/products/756942.jpg">'
        '<td class="cell-half-price">28 509 руб.</td>'
    )
    result = parser._parse_search_row(row)
    assert result is not None
    assert result["image_url"] == "https://static.nix.ru/images/products/756942.jpg"
