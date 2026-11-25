"""Fictional search fixtures and the adapter contract for future MCP tools."""

import re
from collections.abc import Callable
from copy import deepcopy
from typing import Literal, NotRequired, TypedDict

from pydantic import BaseModel, Field


class Constraints(BaseModel):
    budget_usd: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    brand: str | None = None
    category: str | None = None
    product_type: str | None = None
    connectivity: Literal["wireless", "wired"] | None = None
    eco_friendly: bool = False


SearchToolName = Literal["rag.search", "web.search"]


class Product(TypedDict):
    id: str
    title: NotRequired[str]
    name: NotRequired[str]  # Accepted from existing adapters and retained in results.
    brand: NotRequired[str | None]
    category: str
    price_usd: float
    is_mock: bool
    rating: NotRequired[float | None]
    ingredients: NotRequired[list[str] | None]
    document_id: NotRequired[str | None]
    source_url: NotRequired[str | None]
    source: NotRequired[str | None]
    product_type: NotRequired[str | None]
    category_path: NotRequired[list[str] | None]  # Broad to narrow, e.g. Electronics > Headphones.
    eco_evidence: NotRequired[str | None]
    features: NotRequired[list[str] | None]
    search_tool: NotRequired[SearchToolName]


SearchTool = Callable[[str, Constraints], list[Product]]


def _label_words(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.casefold())
    return {w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in words}


def label_matches(term: str, labels: list[str]) -> bool:
    """True when every word of `term` appears in one label, ignoring plural endings.

    "headphones" matches the label "Over-Ear Headphones", and "skin care" matches "Skin Care".
    """
    wanted = _label_words(term)
    return bool(wanted) and any(wanted <= _label_words(label) for label in labels if label)


def _norm_brand(brand: str) -> str:
    return re.sub(r"[^a-z0-9]", "", brand.casefold())


def brand_matches(requested: str, brand: str | None) -> bool:
    """Exact brand or sub-brand: "philips" matches "Philips Norelco"."""
    wanted, actual = _norm_brand(requested), _norm_brand(brand or "")
    return bool(wanted and actual) and (wanted == actual or wanted in actual or actual in wanted)


def _category_labels(product: Product) -> list[str]:
    path = product.get("category_path") or []
    return [product["category"], product.get("product_type") or "", *path]


def product_type_matches(term: str, product: Product) -> bool:
    """Match a product type against the product's own type, not its whole category path.

    Ancestor labels name siblings too: every Amazon headphone sits under
    "Headphones, Earbuds & Accessories", so "earbud headphones" must match the
    product type or the leaf ("Earbud Headphones"), not that shared parent.
    A listing without a type or path falls back to its title.
    """
    path = product.get("category_path") or []
    own = [product.get("product_type") or "", path[-1] if path else ""]
    if any(own):
        return label_matches(term, own)
    return label_matches(term, [product.get("title") or product.get("name") or ""])


_WIRELESS = re.compile(r"\b(?:wireless|bluetooth|true wireless|tws|airpods)\b")
_NOT_WIRELESS = re.compile(r"\bno wireless\b|\bnon[- ]wireless\b")
_WIRED = re.compile(r"\bwired\b|\b3\.5 ?mm\b|connectivity technology:\s*wired")


def _evidence_text(product: Product) -> str:
    features = product.get("features") or []
    parts = [product.get("title") or product.get("name") or "", *features]
    return _NOT_WIRELESS.sub(" ", " ".join(parts).casefold())


def connectivity_matches(wanted: str, product: Product) -> bool:
    """Wireless or wired, from the title and features. Products that offer both pass both."""
    pattern = _WIRELESS if wanted == "wireless" else _WIRED
    return bool(pattern.search(_evidence_text(product)))


def matches(product: Product, constraints: Constraints) -> bool:
    price = product["price_usd"]
    if not 0 <= price < float("inf"):
        return False
    if constraints.budget_usd is not None and price > constraints.budget_usd:
        return False
    if constraints.brand and not brand_matches(constraints.brand, product.get("brand")):
        return False
    labels = _category_labels(product)
    if constraints.product_type and not product_type_matches(constraints.product_type, product):
        return False
    if constraints.connectivity and not connectivity_matches(constraints.connectivity, product):
        return False
    if constraints.eco_friendly and not (product.get("eco_evidence") or "").strip():
        return False
    return not constraints.category or label_matches(constraints.category, labels)


def _fixture(tool: str, sku: str, name: str, brand: str, category: str, price: float) -> Product:
    return {
        "id": sku,
        "title": name,
        "name": name,
        "brand": brand,
        "category": category,
        "price_usd": price,
        "source": f"mock:{tool}:{sku}",
        "is_mock": True,
    }


def _cleaner(tool: str, sku: str, title: str, price: float) -> Product:
    return {
        **_fixture(tool, sku, title, "Demo Spruce", "cleaning products", price),
        "product_type": "stainless-steel cleaner",
    }


_CATALOG = (
    _fixture("rag.search", "demo-101", "Demo Aural Finch", "Demo Aural", "headphones", 79),
    _fixture("rag.search", "demo-102", "Demo Aural Heron", "Demo Aural", "headphones", 149),
    _fixture("rag.search", "demo-103", "Demo Paper Pine 13", "Demo Paper Pine", "laptops", 649),
    _fixture("rag.search", "demo-104", "Demo Lumen Pebble", "Demo Lumen", "speakers", 59),
    {
        **_cleaner("rag.search", "demo-105", "Demo Spruce Stainless Spray", 12),
        "rating": 4.4,
        "ingredients": ["water", "citric acid"],
        "document_id": "demo-cleaning-105",
        "eco_evidence": "The fictional catalog lists a refill pouch for this spray.",
    },
    {
        **_cleaner("rag.search", "demo-106", "Demo Spruce Stainless Refill Kit", 18),
        "eco_evidence": "The fictional catalog lists a reusable dispenser and refill pouch.",
    },
    _cleaner("rag.search", "demo-107", "Demo Spruce Stainless Wipes", 9),
    {
        **_fixture("rag.search", "demo-108", "Demo Spruce Glass Spray", "Demo Spruce", "cleaning products", 8),
        "product_type": "glass cleaner",
        "eco_evidence": "The fictional catalog lists a refill pouch for this glass spray.",
    },
)
_WEB = (
    _fixture("web.search", "demo-201", "Demo Aural Sparrow", "Demo Aural", "headphones", 99),
    _fixture("web.search", "demo-202", "Demo Paper Pine 15", "Demo Paper Pine", "laptops", 799),
    _fixture("web.search", "demo-203", "Demo Lumen Stone", "Demo Lumen", "speakers", 89),
    {
        **_cleaner("web.search", "demo-204", "Demo Spruce Stainless Pump", 14),
        "eco_evidence": "The fictional listing describes a refillable pump bottle.",
    },
)


def rag_search(query: str, constraints: Constraints) -> list[Product]:
    return [deepcopy(product) for product in _CATALOG if matches(product, constraints)]


def web_search(query: str, constraints: Constraints) -> list[Product]:
    return [deepcopy(product) for product in _WEB if matches(product, constraints)]


MOCK_TOOLS: dict[SearchToolName, SearchTool] = {"rag.search": rag_search, "web.search": web_search}
