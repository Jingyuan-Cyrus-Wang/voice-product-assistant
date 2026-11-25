"""Match catalog products to web results and reconcile conflicting prices.

    from rag.reconcile import reconcile
    comparisons = reconcile(catalog_products, web_products, budget_usd=100)

Both inputs use the graph's `Product` shape. Matching signals, strongest first:
1. ASIN: the web result's Amazon URL names the catalog product's ASIN.
2. Model identifier: both titles share an identifier such as "MDR-ZX110AP" or "Charge 4".
3. Brand + title: same brand and enough title-word overlap, with no conflicting identifiers.

Products from different brands, or with conflicting model identifiers ("Charge 4" vs
"Charge 5"), are never merged. Each catalog and web product is used at most once.
"""

import re
from typing import TypedDict

from mock_tools import Product

PRICE_GAP_THRESHOLD = 0.25  # Flag when live and catalog prices differ by more than 25%.
MIN_TITLE_OVERLAP = 0.5

_ASIN_IN_URL = re.compile(r"amazon\.[a-z.]+/(?:.*/)?(?:dp|gp/product)/([A-Z0-9]{10})", re.IGNORECASE)
_SPEC_TOKEN = re.compile(
    r"^(?:\d+(?:gb|tb|mb|ft|in|mm|cm|m|w|mah|hz|khz|mhz|ghz|p|k|oz|ml|l|lb|lbs|v|a|x|pk|pack|pcs|pc|ct|"
    r"st|nd|rd|th|gen|mbps|gbps|db|h|hr|hrs|foot|feet|inch|inches|ounce|ounces|fl|lb|count)|ipx?\d+|"
    r"usb\d*|cat\d+[a-z]?|wifi\d*|bt\d+|spf\d+|rj\d+|ddr\d+[a-z]?|pc\d+|hdmi\d*|[a-z]\d|\d[a-z])$"
)
_NOT_MODEL_WORDS = frozenset(
    "pack of set count ct x pcs pieces bluetooth version v usb cat gen generation size up to "
    "and with for in the a by spf ipx ip series".split()
)
_UNIT_WORDS = frozenset(
    "oz ounce ounces fl ml l lb lbs g kg pack packs count ct pcs pieces piece inch inches in ft foot feet "
    "mm cm m gb tb w watt watts hours hour hrs h mah pairs pair sheets wipes capsules tablets".split()
)
_VARIANT_WORDS = frozenset("pro max mini lite plus ultra extreme se air xl pm am".split())
_TITLE_STOPWORDS = frozenset("a an and for in of on or the to with by from new".split())


class PriceComparison(TypedDict):
    catalog_usd: float | None
    catalog_source: str | None
    live_usd: float | None
    live_source: str | None
    difference_usd: float | None
    difference_pct: float | None


class Comparison(TypedDict):
    catalog: Product | None
    web: Product | None
    match_method: str | None
    match_confidence: float
    price: PriceComparison
    effective_price_usd: float
    within_budget: bool | None
    flags: list[str]


def _norm_brand(brand: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (brand or "").casefold())


def _title(product: Product) -> str:
    return product.get("title") or product.get("name") or ""


def _words(title: str) -> list[str]:
    return re.findall(r"[a-z0-9]+(?:[./-][a-z0-9]+)*", title.casefold())


def model_ids(title: str) -> set[str]:
    """Identifiers that distinguish one model from another, normalized for comparison."""
    words = _words(title)
    ids = set()
    for i, word in enumerate(words):
        compact = re.sub(r"[./-]", "", word)
        previous = words[i - 1].rstrip(".") if i > 0 else ""
        following = words[i + 1] if i + 1 < len(words) else ""
        has_letter, has_digit = re.search(r"[a-z]", compact), re.search(r"\d", compact)
        if (ordinal := re.fullmatch(r"(\d+)(?:st|nd|rd|th)", compact)) and following.startswith("gen"):
            ids.add(f"GEN{ordinal.group(1)}")  # "2nd Generation" vs "5th Gen"
        elif previous == "no" and re.fullmatch(r"\d+[a-z]?", compact):
            ids.add(f"NO{compact.upper()}")  # Product lines such as "No. 3" and "No. 4C"
        elif has_letter and has_digit and len(compact) >= 3 and not _SPEC_TOKEN.match(compact):
            ids.add(compact.upper())
        elif compact.isdigit() and "." not in word and previous:
            is_year = len(compact) == 4 and 1990 <= int(compact) <= 2035
            if (previous.isalpha() and previous not in _NOT_MODEL_WORDS and len(compact) <= 5
                    and following not in _UNIT_WORDS and not is_year):
                ids.add(f"{previous}{compact}".upper())
    return ids


def variant_attributes(title: str) -> tuple[frozenset[str], frozenset[str]]:
    """Variant words ("pro", "lite") and storage capacities ("32gb") that must agree."""
    words = set(_words(title))
    storage = frozenset(re.sub(r"\s", "", m).casefold() for m in re.findall(r"\b\d+\s?[GT]B\b", title, re.I))
    return frozenset(words & _VARIANT_WORDS), storage


def _conflicting_variants(a: str, b: str) -> bool:
    (a_variants, a_storage), (b_variants, b_storage) = variant_attributes(a), variant_attributes(b)
    return a_variants != b_variants or bool(a_storage and b_storage and a_storage != b_storage)


def brands_compatible(catalog: Product, web: Product) -> bool:
    """Same brand, a sub-brand ("Philips" / "Philips Norelco"), or one brand named in the other's title."""
    a, b = _norm_brand(catalog.get("brand")), _norm_brand(web.get("brand"))
    if not a or not b or a == b or a in b or b in a:
        return True
    return a in _norm_brand(_title(web)) or b in _norm_brand(_title(catalog))


def _title_overlap(a: str, b: str, brands: set[str] = frozenset()) -> float:
    """Share of the shorter title's words found in the other, ignoring brand words."""
    ignored = _TITLE_STOPWORDS | brands
    left = {w for w in _words(a) if w not in ignored}
    right = {w for w in _words(b) if w not in ignored}
    return len(left & right) / min(len(left), len(right)) if left and right else 0.0


def asin_from_url(url: str | None) -> str | None:
    match = _ASIN_IN_URL.search(url or "")
    return match.group(1).upper() if match else None


def match_score(catalog: Product, web: Product) -> tuple[str, float] | None:
    """Return (method, confidence) when the two listings are the same product."""
    if (asin := asin_from_url(web.get("source_url"))) and asin == catalog["id"].upper():
        return "asin", 1.0
    if not brands_compatible(catalog, web):
        return None
    catalog_title, web_title = _title(catalog), _title(web)
    catalog_ids, web_ids = model_ids(catalog_title), model_ids(web_title)
    if catalog_ids and web_ids:
        if not catalog_ids & web_ids:
            return None
        return None if _conflicting_variants(catalog_title, web_title) else ("model_number", 0.9)
    brand_words = set(_words(f"{catalog.get('brand') or ''} {web.get('brand') or ''}"))
    overlap = _title_overlap(catalog_title, web_title, brand_words)
    has_brands = catalog.get("brand") and web.get("brand")
    if has_brands and overlap >= MIN_TITLE_OVERLAP and not _conflicting_variants(catalog_title, web_title):
        return "brand_title", round(0.5 + 0.3 * overlap, 2)
    return None


def _price(catalog: Product | None, web: Product | None) -> PriceComparison:
    catalog_usd = catalog["price_usd"] if catalog else None
    live_usd = web["price_usd"] if web else None
    difference = round(live_usd - catalog_usd, 2) if catalog_usd is not None and live_usd is not None else None
    return {
        "catalog_usd": catalog_usd,
        "catalog_source": (catalog.get("price_source") or "catalog") if catalog else None,
        "live_usd": live_usd,
        "live_source": (web.get("source_url") or web.get("source")) if web else None,
        "difference_usd": difference,
        "difference_pct": round(difference / catalog_usd, 3) if difference is not None and catalog_usd else None,
    }


def _comparison(catalog: Product | None, web: Product | None, method: str | None, confidence: float,
                budget_usd: float | None) -> Comparison:
    price = _price(catalog, web)
    effective = price["live_usd"] if price["live_usd"] is not None else price["catalog_usd"]
    flags = []
    if catalog is None:
        flags.append("web_only")
    elif web is None:
        flags.append("catalog_price_only")
    elif price["difference_pct"] is not None and abs(price["difference_pct"]) > PRICE_GAP_THRESHOLD:
        flags.append("price_gap")
    within = None if budget_usd is None else effective <= budget_usd
    if within is False and price["catalog_usd"] is not None and price["catalog_usd"] <= budget_usd:
        flags.append("over_budget_at_live_price")
    if method == "brand_title":
        flags.append("fuzzy_match")
    return {
        "catalog": catalog, "web": web, "match_method": method, "match_confidence": confidence,
        "price": price, "effective_price_usd": effective, "within_budget": within, "flags": flags,
    }


def reconcile(catalog: list[Product], web: list[Product], budget_usd: float | None = None) -> list[Comparison]:
    """Pair each catalog product with at most one web result, strongest matches first."""
    candidates = sorted(
        ((score[1], i, j, score[0]) for i, c in enumerate(catalog) for j, w in enumerate(web)
         if (score := match_score(c, w))),
        key=lambda item: (-item[0], item[1], item[2]),
    )
    paired: dict[int, tuple[int, str, float]] = {}
    used_web: set[int] = set()
    for confidence, i, j, method in candidates:
        if i not in paired and j not in used_web:
            paired[i] = (j, method, confidence)
            used_web.add(j)
    results = []
    for i, product in enumerate(catalog):
        if i in paired:
            j, method, confidence = paired[i]
            results.append(_comparison(product, web[j], method, confidence, budget_usd))
        else:
            results.append(_comparison(product, None, None, 0.0, budget_usd))
    results.extend(_comparison(None, w, None, 0.0, budget_usd) for j, w in enumerate(web) if j not in used_web)
    return results


def summarize(comparison: Comparison) -> dict:
    """A compact, JSON-friendly comparison row that references products by ID."""
    catalog, web = comparison["catalog"], comparison["web"]
    return {
        "title": (catalog or web).get("title") or (catalog or web).get("name"),
        "catalog_id": catalog["id"] if catalog else None,
        "web_id": web["id"] if web else None,
        "match_method": comparison["match_method"],
        "match_confidence": comparison["match_confidence"],
        **{f"price_{k}": v for k, v in comparison["price"].items()},
        "effective_price_usd": comparison["effective_price_usd"],
        "within_budget": comparison["within_budget"],
        "flags": comparison["flags"],
    }


def reconcile_graph_products(products: list[Product], budget_usd: float | None = None) -> list[Comparison]:
    """Split the graph's combined product list by `search_tool` and reconcile it."""
    catalog = [p for p in products if p.get("search_tool") == "rag.search"]
    web = [p for p in products if p.get("search_tool") == "web.search"]
    return reconcile(catalog, web, budget_usd)
