"""Build the private product catalog from Amazon Reviews 2023 (McAuley Lab).

Streams category metadata and review files, keeps priced products, attaches the most
useful review snippets, and writes one JSON record per product in the shape that the
`rag.search` adapter returns. Only the standard library is used.

    python -m rag.preprocess                       # Beauty + Electronics, default caps
    python -m rag.preprocess --categories Electronics --max-products 500

Dataset: https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023
"""

import argparse
import heapq
import html
import json
import math
import re
import sys
import time
import urllib.request
from collections.abc import Iterable, Iterator
from datetime import datetime, timezone
from pathlib import Path

BASE_URL = "https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/resolve/main/raw"
CATEGORIES = {
    "Beauty_and_Personal_Care": "beauty and personal care",
    "Electronics": "electronics",
    "Sports_and_Outdoors": "sports and outdoors",
    "Toys_and_Games": "toys and games",
}
DEFAULT_CATEGORIES = ["Beauty_and_Personal_Care", "Electronics"]
# Listings that are services or add-ons rather than products.
EXCLUDED_PRODUCT_TYPES = frozenset({"electronics warranties", "protection plans"})
SOURCE_LABEL = "Amazon Reviews 2023 metadata snapshot"

_ML_PER_FL_OZ = 29.5735
_SIZE_FIELDS = ("Liquid Volume", "Item Volume", "Unit Count")
_SIZE_RE = re.compile(
    r"(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>fl\.?\s*oz|fluid\s*ounces?|milliliters?|ml|ounces?|oz|count)\b",
    re.IGNORECASE,
)
_TITLE_SIZE = re.compile(
    r"(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>fl\.?\s*oz|fluid\s*ounces?|milliliters?|ml|ounces?|oz|ct|count|pcs|pieces)\b",
    re.IGNORECASE,
)
_ECO_RE = re.compile(
    r"\b(refill(?:able|s)?|recycl(?:able|ed)|biodegradable|compostable|plastic[- ]free|"
    r"reusable|zero[- ]waste|sustainabl[ey]|plant[- ]based packaging)\b",
    re.IGNORECASE,
)
_BRAND_FIELDS = ("Brand", "Brand Name")
_INGREDIENT_FIELDS = ("Ingredients", "Active Ingredients")


def open_lines(source: str) -> Iterator[bytes]:
    """Yield raw JSONL lines from a local path or an HTTPS URL without loading it all."""
    if source.startswith(("http://", "https://")):
        with urllib.request.urlopen(source) as response:
            yield from response
    else:
        with open(source, "rb") as handle:
            yield from handle


def _normalize_size(value: float, unit: str) -> dict | None:
    unit = re.sub(r"\s+", " ", unit.casefold())
    if value <= 0:
        return None
    if unit.startswith(("ml", "milliliter")):
        return {"value": round(value / _ML_PER_FL_OZ, 3), "unit": "fl oz"}
    if unit.startswith(("fl", "fluid")):
        return {"value": value, "unit": "fl oz"}
    if unit.startswith(("oz", "ounce")):
        return {"value": value, "unit": "oz"}
    if value > 1:  # "1 Count" carries no comparison value.
        return {"value": value, "unit": "count"}
    return None


def _title_size(title: str) -> dict | None:
    """Read sizes such as "8 oz", "100ml", "2 x 25 ct", or "3.4 fl oz (Pack of 2)" from a title."""
    multi = re.search(r"(\d+)\s*[x×]\s*" + _TITLE_SIZE.pattern, title, re.IGNORECASE)
    match = multi or _TITLE_SIZE.search(title)
    if not match:
        return None
    count = int(multi.group(1)) if multi else 1
    if not multi and (pack := re.search(r"\bpack of (\d+)\b", title, re.IGNORECASE)):
        count = int(pack.group(1))
    unit = match["unit"].casefold()
    unit = "count" if unit in {"ct", "count", "pcs", "pieces"} else unit
    return _normalize_size(float(match["value"]) * count, unit)


def parse_size(details: dict, title: str = "") -> dict | None:
    """Return a comparable package size, e.g. {"value": 8.0, "unit": "fl oz"}."""
    for field in _SIZE_FIELDS:
        match = _SIZE_RE.search(str(details.get(field) or ""))
        if match and (size := _normalize_size(float(match["value"]), match["unit"])):
            return size
    return _title_size(title) if title else None


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text))).strip()


def _eco_evidence(texts: Iterable[str]) -> str | None:
    """Return the first seller-stated sentence that names a specific eco attribute."""
    for text in texts:
        for sentence in re.split(r"(?<=[.!?])\s+", _clean_text(text)):
            if _ECO_RE.search(sentence):
                return f"Seller states: {sentence[:240]}"
    return None


def _ingredients(details: dict) -> list[str] | None:
    for field in _INGREDIENT_FIELDS:
        if value := details.get(field):
            items = [part.strip().replace("_", " ") for part in str(value).split(",")]
            return [item for item in items if item] or None
    return None


def valid_price(value) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        price = float(value)
        return price if math.isfinite(price) and price > 0 else None
    return None


def select_products(lines: Iterable[bytes], max_products: int, max_rows: int | None) -> tuple[list[dict], dict]:
    """Keep the `max_products` most-reviewed priced rows among the first `max_rows`."""
    heap: list[tuple[int, int, dict]] = []
    stats = {"scanned": 0, "priced": 0, "skipped_unpriced": 0, "skipped_invalid": 0}
    for index, raw in enumerate(lines):
        if max_rows is not None and index >= max_rows:
            break
        stats["scanned"] += 1
        try:
            row = json.loads(raw)
        except ValueError:
            stats["skipped_invalid"] += 1
            continue
        if not row.get("parent_asin") or not (row.get("title") or "").strip():
            stats["skipped_invalid"] += 1
            continue
        path = row.get("categories") or []
        if path and path[-1].casefold() in EXCLUDED_PRODUCT_TYPES:
            stats["skipped_excluded"] = stats.get("skipped_excluded", 0) + 1
            continue
        if valid_price(row.get("price")) is None:
            stats["skipped_unpriced"] += 1
            continue
        stats["priced"] += 1
        item = (int(row.get("rating_number") or 0), index, row)
        if len(heap) < max_products:
            heapq.heappush(heap, item)
        elif item[:2] > heap[0][:2]:
            heapq.heapreplace(heap, item)
    rows = [row for _, _, row in sorted(heap, key=lambda item: (-item[0], item[1]))]
    return rows, stats


def collect_reviews(
    lines: Iterable[bytes], asins: set[str], per_product: int, max_rows: int | None, min_chars: int = 40
) -> tuple[dict[str, list[dict]], dict]:
    """Keep the most helpful verified review snippets for each selected product."""
    best: dict[str, list[tuple[tuple, int, dict]]] = {}
    stats = {"scanned": 0, "matched": 0}
    for index, raw in enumerate(lines):
        if max_rows is not None and index >= max_rows:
            break
        stats["scanned"] += 1
        try:
            row = json.loads(raw)
        except ValueError:
            continue
        if row.get("parent_asin") not in asins:
            continue
        text = _clean_text(row.get("text") or "")
        if len(text) < min_chars:
            continue
        stats["matched"] += 1
        snippet = {
            "title": _clean_text(row.get("title") or ""),
            "text": text[:400],
            "rating": row.get("rating"),
            "helpful_vote": int(row.get("helpful_vote") or 0),
            "verified_purchase": bool(row.get("verified_purchase")),
        }
        key = (snippet["verified_purchase"], snippet["helpful_vote"], min(len(text), 400))
        bucket = best.setdefault(row["parent_asin"], [])
        if len(bucket) < per_product:
            heapq.heappush(bucket, (key, index, snippet))
        elif (key, index) > bucket[0][:2]:
            heapq.heapreplace(bucket, (key, index, snippet))
    reviews = {
        asin: [snippet for _, _, snippet in sorted(bucket, key=lambda item: item[:2], reverse=True)]
        for asin, bucket in best.items()
    }
    return reviews, stats


def to_record(row: dict, category: str, reviews: list[dict]) -> dict:
    details = row.get("details") or {}
    asin = row["parent_asin"]
    price = valid_price(row["price"])
    title = _clean_text(row["title"])
    features = [_clean_text(text) for text in row.get("features") or [] if text]
    description = [_clean_text(text) for text in row.get("description") or [] if text]
    path = [part for part in row.get("categories") or [] if part]
    brand = next((str(details[f]).strip() for f in _BRAND_FIELDS if details.get(f)), None) or (
        (row.get("store") or "").strip() or None
    )
    size = parse_size(details, title)
    price_per_unit = (
        {"value": round(price / size["value"], 4), "unit": f"USD/{size['unit']}"} if size else None
    )
    embedding_text = "\n".join(
        [title, *features, *(f"Review: {review['text']}" for review in reviews)]
    )
    return {
        "id": asin,
        "title": title,
        "brand": brand,
        "category": category,
        "category_path": path,
        "product_type": path[-1].casefold() if path else None,
        "price_usd": price,
        "price_source": SOURCE_LABEL,
        "size": size,
        "price_per_unit": price_per_unit,
        "rating": row.get("average_rating"),
        "rating_count": int(row.get("rating_number") or 0),
        "ingredients": _ingredients(details),
        "eco_evidence": _eco_evidence([*features, *description]),
        "features": features,
        "description": description,
        "details": details,
        "review_snippets": reviews,
        "embedding_text": embedding_text,
        "source_url": f"https://www.amazon.com/dp/{asin}",
        "document_id": f"amazon-reviews-2023:{asin}",
        "is_mock": False,
    }


def build_category(name: str, args: argparse.Namespace, meta_source: str, review_source: str) -> tuple[list[dict], dict]:
    start = time.monotonic()
    rows, meta_stats = select_products(open_lines(meta_source), args.max_products, args.meta_rows)
    log(f"{name}: kept {len(rows)} priced products from {meta_stats['scanned']:,} metadata rows")
    asins = {row["parent_asin"] for row in rows}
    reviews, review_stats = collect_reviews(
        open_lines(review_source), asins, args.reviews_per_product, args.review_rows
    )
    records = [to_record(row, CATEGORIES[name], reviews.get(row["parent_asin"], [])) for row in rows]
    stats = {
        "meta": meta_stats,
        "reviews": review_stats,
        "products": len(records),
        "with_reviews": sum(bool(r["review_snippets"]) for r in records),
        "with_size": sum(r["size"] is not None for r in records),
        "with_eco_evidence": sum(r["eco_evidence"] is not None for r in records),
        "with_ingredients": sum(r["ingredients"] is not None for r in records),
        "seconds": round(time.monotonic() - start, 1),
    }
    log(f"{name}: {stats['with_reviews']}/{len(records)} products have review snippets "
        f"({review_stats['scanned']:,} review rows scanned)")
    return records, stats


def log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def _optional_int(value: str) -> int | None:
    return None if value.casefold() in {"all", "none"} else int(value)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--categories", nargs="+", choices=sorted(CATEGORIES), default=DEFAULT_CATEGORIES)
    parser.add_argument("--max-products", type=int, default=2500, help="Products kept per category")
    parser.add_argument("--meta-rows", type=_optional_int, default=300_000,
                        help="Metadata rows scanned per category, or 'all'")
    parser.add_argument("--review-rows", type=_optional_int, default=3_000_000,
                        help="Review rows scanned per category, or 'all'")
    parser.add_argument("--reviews-per-product", type=int, default=3)
    parser.add_argument("--source", default=BASE_URL,
                        help="Base URL or local directory with meta_categories/ and review_categories/")
    parser.add_argument("--out", type=Path, default=Path("data/processed"))
    args = parser.parse_args(argv)

    args.out.mkdir(parents=True, exist_ok=True)
    manifest = {
        "dataset": "McAuley-Lab/Amazon-Reviews-2023",
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "price_note": "Prices are snapshot values from the dataset, not current prices.",
        "parameters": {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(args).items()},
        "categories": {},
    }
    with open(args.out / "products.jsonl", "w", encoding="utf-8") as output:
        for name in args.categories:
            records, stats = build_category(
                name,
                args,
                f"{args.source}/meta_categories/meta_{name}.jsonl",
                f"{args.source}/review_categories/{name}.jsonl",
            )
            for record in records:
                output.write(json.dumps(record, ensure_ascii=False) + "\n")
            manifest["categories"][name] = stats
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    log(f"Wrote {sum(s['products'] for s in manifest['categories'].values())} products to {args.out}")


if __name__ == "__main__":
    main()
