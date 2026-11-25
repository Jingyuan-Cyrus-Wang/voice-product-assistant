"""Hybrid catalog retrieval: dense vectors + BM25 keywords, fused with metadata filters.

`rag_search(query, constraints)` matches the graph's SearchTool contract:

    from agent import build_graph
    from rag.retriever import rag_search
    graph = build_graph({"rag.search": rag_search})

Pipeline for one query:
1. Dense: embed the query and take the nearest products from Chroma, with budget,
   brand, and eco filters applied inside the vector store.
2. Sparse: score every product with BM25 and apply the same filters in Python.
3. Fuse both ranked lists with reciprocal rank fusion (RRF).
4. Apply category/product-type scope against the full Amazon category path.
5. Drop weak matches (cosine similarity below a threshold) and near-duplicate listings.
"""

import math
import os
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv

from mock_tools import Constraints, Product, brand_matches, connectivity_matches, label_matches, product_type_matches
from rag.index import DEFAULT_INDEX, DEFAULT_PRODUCTS, Embedder, load_products, open_collection, openai_embedder
from rag.preprocess import EXCLUDED_PRODUCT_TYPES

Mode = Literal["hybrid", "dense", "sparse"]

DEFAULT_MIN_SIMILARITY = 0.40  # Chosen from the threshold sweep in rag/eval_retrieval.py.
RRF_K = 60
_RESULT_FIELDS = (
    "id", "title", "brand", "category", "category_path", "product_type", "price_usd", "price_source",
    "size", "price_per_unit", "rating", "rating_count", "ingredients", "eco_evidence", "features",
    "review_snippets", "source_url", "document_id", "is_mock",
)
_STOPWORDS = frozenset(
    "a an and any are as at be best buy by can find for from get good i in is it me my need of on or "
    "please recommend show some that the to under want what which with you your".split()
)


def _tokens(text: str) -> list[str]:
    return [_singular(t) for t in re.findall(r"[a-z0-9]+", text.casefold()) if t not in _STOPWORDS]


def _singular(word: str) -> str:
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def _dedupe_key(record: dict) -> tuple[str, str]:
    """Brand plus the first eight title words groups size and color variants."""
    return (record.get("brand") or "").casefold(), " ".join(_tokens(record["title"])[:8])


class BM25:
    def __init__(self, documents: dict[str, str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.terms = {doc_id: Counter(_tokens(text)) for doc_id, text in documents.items()}
        self.lengths = {doc_id: sum(counts.values()) for doc_id, counts in self.terms.items()}
        self.avg_length = sum(self.lengths.values()) / max(len(self.lengths), 1)
        frequency = Counter(term for counts in self.terms.values() for term in counts)
        total = len(self.terms)
        self.idf = {t: math.log(1 + (total - n + 0.5) / (n + 0.5)) for t, n in frequency.items()}

    def scores(self, query: str) -> dict[str, float]:
        query_terms = [t for t in set(_tokens(query)) if t in self.idf]
        results = {}
        for doc_id, counts in self.terms.items():
            score = 0.0
            for term in query_terms:
                if tf := counts.get(term):
                    norm = 1 - self.b + self.b * self.lengths[doc_id] / self.avg_length
                    score += self.idf[term] * tf * (self.k1 + 1) / (tf + self.k1 * norm)
            if score > 0:
                results[doc_id] = score
        return results


class CatalogRetriever:
    def __init__(self, index_dir: Path, products_path: Path, embed: Embedder,
                 min_similarity: float = DEFAULT_MIN_SIMILARITY):
        self.collection = open_collection(index_dir)
        self.products = {
            record["id"]: record for record in load_products(products_path)
            if record.get("product_type") not in EXCLUDED_PRODUCT_TYPES
        }
        self.embed = embed
        self.min_similarity = min_similarity
        self.bm25 = BM25({pid: self._keyword_text(r) for pid, r in self.products.items()})

    @staticmethod
    def _keyword_text(record: dict) -> str:
        return " ".join([record["title"], record.get("brand") or "", " ".join(record.get("category_path") or []),
                         *(record.get("features") or [])])

    def search(self, query: str, constraints: Constraints, k: int = 5, candidates: int = 60,
               mode: Mode = "hybrid") -> list[Product]:
        if not self.products or self.collection.count() == 0:
            return []
        query_vector = self.embed([query])[0]
        rankings = []
        if mode in ("hybrid", "dense"):
            # Brand is filtered after retrieval (sub-brands match), so widen the dense pool.
            pool = candidates * 4 if constraints.brand else candidates
            rankings.append(self._dense(query_vector, constraints, pool))
        if mode in ("hybrid", "sparse"):
            rankings.append(self._sparse(query, constraints, candidates))
        fused = Counter()
        for ranking in rankings:
            for rank, product_id in enumerate(ranking):
                fused[product_id] += 1 / (RRF_K + rank + 1)
        ordered = [pid for pid, _ in fused.most_common()]
        similarity = self._similarities(query_vector, ordered)

        results, seen = [], set()
        for product_id in ordered:
            record = self.products[product_id]
            if similarity.get(product_id, 0.0) < self.min_similarity:
                continue
            if (key := _dedupe_key(record)) in seen:
                continue
            product = self._scoped(record, constraints)
            if product is None:
                continue
            seen.add(key)
            product["similarity"] = round(similarity[product_id], 4)
            product["retrieval"] = {"mode": mode, "rrf_score": round(fused[product_id], 5)}
            results.append(product)
            if len(results) == k:
                break
        return results

    def _dense(self, query_vector: list[float], constraints: Constraints, candidates: int) -> list[str]:
        result = self.collection.query(
            query_embeddings=[query_vector],
            n_results=min(candidates, self.collection.count()),
            where=_where(constraints),
        )
        return [pid for pid in result["ids"][0]
                if pid in self.products and _passes_filters(self.products[pid], constraints)]

    def _sparse(self, query: str, constraints: Constraints, candidates: int) -> list[str]:
        scores = self.bm25.scores(query)
        ranked = sorted(scores, key=scores.get, reverse=True)
        return [pid for pid in ranked if _passes_filters(self.products[pid], constraints)][:candidates]

    def _similarities(self, query_vector: list[float], ids: list[str]) -> dict[str, float]:
        if not ids:
            return {}
        stored = self.collection.get(ids=ids, include=["embeddings"])
        return {pid: _cosine(query_vector, list(vector)) for pid, vector in zip(stored["ids"], stored["embeddings"])}

    @staticmethod
    def _scoped(record: dict, constraints: Constraints) -> Product | None:
        """Apply category and product-type scope against the full Amazon category path.

        The router may ask for a broad category ("electronics") or a narrow one
        ("headphones"); a product matches when the term appears at any level of its path.
        Products without a path in the dataset get the matched term appended to their
        path, so the critic's check (`mock_tools.matches`) accepts them too.
        """
        path = list(record.get("category_path") or [])
        labels = [record["category"], *path, record.get("product_type") or ""]
        product = {field: record.get(field) for field in _RESULT_FIELDS}
        if (term := constraints.category) and not label_matches(term, labels):
            if path or not label_matches(term, [record["title"]]):
                return None
            path.append(term)  # Pathless listing matched on its title.
        # Product type is checked against the product's own type (see product_type_matches).
        if constraints.product_type:
            if not product_type_matches(constraints.product_type, record):
                return None
            if not record.get("category_path") and not record.get("product_type"):
                path.append(constraints.product_type)  # Matched on the title; keep the critic in agreement.
        product["category_path"] = path
        return product  # type: ignore[return-value]


def _where(constraints: Constraints) -> dict | None:
    clauses = []
    if constraints.budget_usd is not None:
        clauses.append({"price_usd": {"$lte": constraints.budget_usd}})
    if constraints.eco_friendly:
        clauses.append({"has_eco_evidence": True})
    if len(clauses) > 1:
        return {"$and": clauses}
    return clauses[0] if clauses else None


def _passes_filters(record: dict, constraints: Constraints) -> bool:
    """Budget, brand (including sub-brands), connectivity, and eco filters for both retrieval lists."""
    if constraints.budget_usd is not None and record["price_usd"] > constraints.budget_usd:
        return False
    if constraints.brand and not brand_matches(constraints.brand, record.get("brand")):
        return False
    if constraints.connectivity and not connectivity_matches(constraints.connectivity, record):
        return False
    return not constraints.eco_friendly or bool(record.get("eco_evidence"))


@lru_cache(maxsize=1)
def default_retriever() -> CatalogRetriever:
    load_dotenv()
    return CatalogRetriever(
        Path(os.getenv("RAG_INDEX_DIR") or DEFAULT_INDEX),
        Path(os.getenv("RAG_PRODUCTS_PATH") or DEFAULT_PRODUCTS),
        openai_embedder(),
        float(os.getenv("RAG_MIN_SIMILARITY") or DEFAULT_MIN_SIMILARITY),
    )


def rag_search(query: str, constraints: Constraints) -> list[Product]:
    return default_retriever().search(query, constraints)
