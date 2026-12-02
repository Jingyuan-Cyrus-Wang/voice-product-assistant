"""Search providers and normalization for the shopping MCP service."""

import hashlib
import importlib
import math
import os
import re
from collections.abc import Mapping
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx

MAX_SEARCH_QUERY_CHARS = 500
SERPER_ENDPOINT = "https://google.serper.dev/shopping"
USD_PRICE = re.compile(r"(?:US\s*)?\$\s*(\d+(?:,\d{3})*(?:\.\d{2})?)")
def fixture_search(query, constraints, *, web=False):
    """Use clearly labeled fixtures for the two supported catalog categories."""
    if re.search(r"earbuds?|headphones?|earphones?", query, re.I):
        product = {
            "id": "demo-earbuds", "title": "Demo Audio X100 Wireless Earbuds",
            "brand": "Demo Audio", "category": "headphones",
            "product_type": "earbud headphones", "price_usd": 79.0 if web else 59.0,
        }
    elif re.search(r"moisturi[sz]|face cream", query, re.I):
        product = {
            "id": "demo-moisturizer", "title": "Demo Beauty Daily Moisturizer",
            "brand": "Demo Beauty", "category": "moisturizers",
            "price_usd": 13.0 if web else 12.0,
        }
    else:
        return []
    product["is_mock"] = True
    if web:
        product["source_url"] = f"https://example.invalid/{product['id']}"
        product["id"] = "web-" + product["id"]
    else:
        product["document_id"] = "fixture-" + product["id"]
    return [product]


def team_catalog_search(query, constraints):
    from mock_tools import Constraints
    from rag.retriever import rag_search

    return rag_search(query, Constraints.model_validate(constraints))


def load_catalog_search():
    spec = os.getenv("CATALOG_SEARCH_FUNCTION", "").strip()
    if not spec:
        return team_catalog_search
    module, separator, name = spec.partition(":")
    if not separator or not module or not name:
        raise RuntimeError("Set CATALOG_SEARCH_FUNCTION to module:function.")
    lookup = getattr(importlib.import_module(module), name)
    if not callable(lookup):
        raise TypeError("CATALOG_SEARCH_FUNCTION must point to a callable.")
    return lookup


def catalog_search(query, constraints):
    """Call the team's configured local search function and preserve provenance."""
    results = []
    for row in load_catalog_search()(query, constraints):
        if not isinstance(row, Mapping):
            raise TypeError("Catalog search must return mappings.")
        id_ = row.get("id") or row.get("sku") or row.get("asin")
        doc = row.get("document_id") or row.get("doc_id")
        title = row.get("title")
        price = row.get("price_usd", row.get("price"))
        if not id_ or not doc or not isinstance(title, str) or not title.strip():
            raise ValueError("Catalog rows require id, title and document_id.")
        if isinstance(price, bool) or not isinstance(price, (int, float)) or not math.isfinite(price) or price < 0:
            continue
        item = {
            "id": str(id_), "title": title.strip(), "document_id": str(doc),
            "price_usd": float(price), "category": row.get("category") or "",
            "is_mock": bool(row.get("is_mock", False)),
        }
        for field in ("brand", "rating", "rating_count", "ingredients", "product_type",
                      "eco_evidence", "category_path", "features", "size", "price_per_unit",
                      "price_source", "review_snippets"):
            if row.get(field) is not None:
                item[field] = row[field]
        results.append(item)
        if len(results) >= 20:
            break
    return results


def shopping_results(payload):
    """Retain source URLs and single USD prices explicitly reported by the provider."""
    items = []
    seen_urls = set()
    for row in payload.get("shopping", []):
        title, url, raw_price = (row.get(key) for key in ("title", "link", "price"))
        if not all(isinstance(value, str) for value in (title, url, raw_price)):
            continue
        link = urlsplit(url)
        match = USD_PRICE.fullmatch(raw_price.strip())
        if link.scheme != "https" or not link.hostname or not match or not title.strip():
            continue
        price = float(match[1].replace(",", ""))
        if not math.isfinite(price):
            continue
        # One indexed listing can occur more than once in a shopping response.
        # IDs are URL-based, so keep its first ranked offer once rather than
        # reusing a citation ID for multiple prices from the same page.
        if url in seen_urls:
            continue
        seen_urls.add(url)
        item = {
            "id": "web-" + hashlib.sha256(url.encode()).hexdigest()[:20],
            "title": title.strip(), "source_url": url, "price_usd": price,
            "snippet": str(row.get("snippet") or ""), "is_mock": False,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
        }
        if isinstance(row.get("brand"), str) and row["brand"].strip():
            item["brand"] = row["brand"].strip()
        if isinstance(row.get("availability"), str):
            item["availability"] = row["availability"]
        items.append(item)
    return items


def web_search(query, constraints):
    key = os.getenv("SERPER_API_KEY")
    if not key:
        raise RuntimeError("Set SERPER_API_KEY for live search.")
    # Send search terms only. Catalog records and credentials never enter the query.
    matches = [constraints.get(field) for field in ("brand", "connectivity", "product_type", "category")]
    terms = " ".join(str(term) for term in matches if term)
    response = httpx.post(
        SERPER_ENDPOINT, headers={"X-API-KEY": key},
        json={"q": (f"{query} {terms}").strip()[:500], "gl": "us", "hl": "en", "num": 10},
        timeout=12,
    )
    response.raise_for_status()
    return shopping_results(response.json())[:10]
