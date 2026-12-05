"""Seam 2: the Daraz adapter recognises Daraz links, and reads each one's product key and
clean URL.

STAND-IN SAMPLES. Ticket 02 has not yet delivered its 20 real URLs from source channels.
The rows below follow the shapes Daraz uses (short links, product pages with tracking or
with another affiliate's code, with and without a SKU, campaign and store pages). Swap in
the real samples when ticket 02 records them; the expectations follow the spec's rules.
"""

import pytest

from app.links.daraz import DarazAdapter

# (url, matches, product key, clean URL). Product key None: a Daraz page that is not a
# product. Short links match (they are Daraz links) but name no product until expanded.
SAMPLES: list[tuple[str, bool, str | None, str | None]] = [
    (
        "https://www.daraz.com.bd/products/xiaomi-redmi-note-13-i350436789-s1712345678.html",
        True,
        "daraz:350436789:1712345678",
        "https://www.daraz.com.bd/products/xiaomi-redmi-note-13-i350436789-s1712345678.html",
    ),
    (
        "https://www.daraz.com.bd/products/walton-fan-i210987654.html",
        True,
        "daraz:210987654",
        "https://www.daraz.com.bd/products/walton-fan-i210987654.html",
    ),
    (
        "https://www.daraz.com.bd/products/earbuds-i401234567-s1800000001.html"
        "?spm=a2a0e.searchlist.list.3.5f3c1b2aXyZ&search=1",
        True,
        "daraz:401234567:1800000001",
        "https://www.daraz.com.bd/products/earbuds-i401234567-s1800000001.html",
    ),
    (
        # Another affiliate's tracking.
        "https://www.daraz.com.bd/products/power-bank-i333222111-s1650000002.html"
        "?laz_trackid=2:mm_150000000_51300000_2010000000:clkgg3abc&mkttid=clkgg3abc"
        "&exlaz=e_abc%3D%3D&dsource=share&laz_share_info=123_100_200_0_100_0",
        True,
        "daraz:333222111:1650000002",
        "https://www.daraz.com.bd/products/power-bank-i333222111-s1650000002.html",
    ),
    (
        "https://www.daraz.com.bd/products/rice-cooker-i287654321.html?utm_source=telegram"
        "&utm_medium=social&utm_campaign=1111",
        True,
        "daraz:287654321",
        "https://www.daraz.com.bd/products/rice-cooker-i287654321.html",
    ),
    (
        # A fragment is not part of the product.
        "https://www.daraz.com.bd/products/t-shirt-i299999999-s1700000003.html#reviews",
        True,
        "daraz:299999999:1700000003",
        "https://www.daraz.com.bd/products/t-shirt-i299999999-s1700000003.html",
    ),
    (
        # No www, plain http: the clean URL is the canonical one.
        "http://daraz.com.bd/products/smart-watch-i366666666.html?spm=abc",
        True,
        "daraz:366666666",
        "https://www.daraz.com.bd/products/smart-watch-i366666666.html",
    ),
    (
        # Upper-case host.
        "https://WWW.DARAZ.COM.BD/products/keyboard-i311111111-s1600000004.html",
        True,
        "daraz:311111111:1600000004",
        "https://www.daraz.com.bd/products/keyboard-i311111111-s1600000004.html",
    ),
    (
        # A product page whose name part is empty.
        "https://www.daraz.com.bd/products/-i344444444.html",
        True,
        "daraz:344444444",
        "https://www.daraz.com.bd/products/-i344444444.html",
    ),
    (
        # The name part is in Bengali (percent-encoded).
        "https://www.daraz.com.bd/products/%E0%A6%B6%E0%A6%BE%E0%A6%A1%E0%A6%BC%E0%A6%BF"
        "-i355555555-s1750000005.html?spm=x",
        True,
        "daraz:355555555:1750000005",
        "https://www.daraz.com.bd/products/%E0%A6%B6%E0%A6%BE%E0%A6%A1%E0%A6%BC%E0%A6%BF"
        "-i355555555-s1750000005.html",
    ),
    (
        # Mobile share links sometimes carry the IDs only in the path.
        "https://www.daraz.com.bd/products/i377777777-s1760000006.html",
        True,
        "daraz:377777777:1760000006",
        "https://www.daraz.com.bd/products/i377777777-s1760000006.html",
    ),
    # Short links: Daraz links, but the product is only known once expanded.
    ("https://s.daraz.com.bd/s.ZK4Ab", True, None, None),
    ("https://s.daraz.com.bd/s.Yq9Lm?share=1", True, None, None),
    ("https://c.daraz.com.bd/t/c.YyAbC", True, None, None),
    ("https://c.daraz.com.bd/t/c.0Bz7Q?sub_aff_id=someone", True, None, None),
    # Daraz pages that are not products.
    ("https://www.daraz.com.bd/shop/walton-official-store/", True, None, None),
    ("https://www.daraz.com.bd/wow/gcp/route/daraz/bd/upr/router?hybrid=1", True, None, None),
    ("https://www.daraz.com.bd/catalog/?q=earbuds", True, None, None),
    # Not Daraz.
    ("https://www.daraz.pk/products/earbuds-i401234567.html", False, None, None),
    ("https://evil-daraz.com.bd.example.com/products/x-i401234567.html", False, None, None),
]


def test_twenty_samples() -> None:
    assert len(SAMPLES) == 20


@pytest.mark.parametrize(("url", "matches", "product_key", "clean_url"), SAMPLES)
def test_daraz_link_recognition(
    url: str, matches: bool, product_key: str | None, clean_url: str | None
) -> None:
    daraz = DarazAdapter()

    assert daraz.matches(url) is matches
    product = daraz.extract(url)
    if product_key is None:
        assert product is None
    else:
        assert product is not None
        assert (product.key, product.clean_url) == (product_key, clean_url)
