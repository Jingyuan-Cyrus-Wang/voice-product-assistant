"""Embed the processed catalog with OpenAI and store it in a persistent Chroma collection.

    python -m rag.index                      # data/processed/products.jsonl -> data/index
    python -m rag.index --limit 200          # quick, cheap trial build

Requires OPENAI_API_KEY. EMBEDDING_MODEL defaults to text-embedding-3-small.
"""

import argparse
import json
import os
import sys
from collections.abc import Callable, Iterable
from pathlib import Path

import chromadb
from dotenv import load_dotenv

Embedder = Callable[[list[str]], list[list[float]]]

COLLECTION = "products"
_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PRODUCTS = _ROOT / "data/processed/products.jsonl"
DEFAULT_INDEX = _ROOT / "data/index"
DEFAULT_MODEL = "text-embedding-3-small"
MAX_EMBED_CHARS = 8000  # Keeps each input well under the model's token limit.


def openai_embedder(model: str | None = None) -> Embedder:
    from openai import OpenAI

    load_dotenv()
    client = OpenAI()
    model = model or os.getenv("EMBEDDING_MODEL") or DEFAULT_MODEL

    def embed(texts: list[str]) -> list[list[float]]:
        response = client.embeddings.create(model=model, input=[t[:MAX_EMBED_CHARS] for t in texts])
        return [item.embedding for item in sorted(response.data, key=lambda item: item.index)]

    embed.model = model  # type: ignore[attr-defined]
    return embed


def load_products(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def chroma_metadata(record: dict) -> dict:
    """Flatten a product into Chroma's scalar-only metadata for filtering."""
    values = {
        "brand": record.get("brand"),
        "brand_lc": (record.get("brand") or "").casefold() or None,
        "category": record.get("category"),
        "product_type": record.get("product_type"),
        "category_path": " > ".join(record.get("category_path") or []),
        "price_usd": record.get("price_usd"),
        "price_per_unit": (record.get("price_per_unit") or {}).get("value"),
        "price_unit": (record.get("price_per_unit") or {}).get("unit"),
        "rating": record.get("rating"),
        "rating_count": record.get("rating_count"),
        "has_eco_evidence": bool(record.get("eco_evidence")),
        "has_ingredients": bool(record.get("ingredients")),
    }
    return {key: value for key, value in values.items() if value is not None}


def open_collection(index_dir: Path, reset: bool = False):
    client = chromadb.PersistentClient(path=str(index_dir))
    if reset:
        try:
            client.delete_collection(COLLECTION)
        except Exception:  # Collection did not exist yet.
            pass
    return client.get_or_create_collection(COLLECTION, configuration={"hnsw": {"space": "cosine"}})


def _batches(items: list, size: int) -> Iterable[list]:
    for start in range(0, len(items), size):
        yield items[start:start + size]


def build_index(records: list[dict], index_dir: Path, embed: Embedder, batch_size: int = 100) -> int:
    collection = open_collection(index_dir, reset=True)
    for done, batch in enumerate(_batches(records, batch_size), start=1):
        texts = [record["embedding_text"] for record in batch]
        collection.add(
            ids=[record["id"] for record in batch],
            embeddings=embed(texts),
            documents=texts,
            metadatas=[chroma_metadata(record) for record in batch],
        )
        print(f"embedded {min(done * batch_size, len(records))}/{len(records)}", file=sys.stderr, flush=True)
    model = getattr(embed, "model", "custom")
    collection.modify(metadata={"embedding_model": model})
    return collection.count()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--products", type=Path, default=DEFAULT_PRODUCTS)
    parser.add_argument("--index", type=Path, default=DEFAULT_INDEX)
    parser.add_argument("--limit", type=int, help="Index only the first N products")
    parser.add_argument("--batch-size", type=int, default=100)
    args = parser.parse_args(argv)

    load_dotenv()
    if not os.getenv("OPENAI_API_KEY"):
        parser.error("Set OPENAI_API_KEY in .env or the environment.")
    records = load_products(args.products)[: args.limit]
    count = build_index(records, args.index, openai_embedder(), args.batch_size)
    print(f"Indexed {count} products in {args.index}", file=sys.stderr)


if __name__ == "__main__":
    main()
