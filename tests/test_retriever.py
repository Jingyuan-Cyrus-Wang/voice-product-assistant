import hashlib
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mock_tools import Constraints
from rag.index import build_index, chroma_metadata
from rag.retriever import CatalogRetriever


def fake_embed(texts):
    """Deterministic bag-of-words vectors, so tests need no API key."""
    vectors = []
    for text in texts:
        vector = [0.0] * 64
        for word in re.findall(r"[a-z]+", text.casefold()):
            vector[int(hashlib.md5(word.encode()).hexdigest(), 16) % 64] += 1.0
        vectors.append(vector)
    return vectors


def _product(asin, title, price, path, brand="Acme", eco=None, category=None):
    return {
        "id": asin, "title": title, "brand": brand, "category": category or path[0].casefold(),
        "category_path": path, "product_type": path[-1].casefold() if path else None, "price_usd": price,
        "rating": 4.5, "rating_count": 100, "eco_evidence": eco, "features": [],
        "review_snippets": [], "embedding_text": title,
        "source_url": f"https://www.amazon.com/dp/{asin}", "document_id": f"amazon-reviews-2023:{asin}",
        "is_mock": False,
    }


PRODUCTS = [
    _product("E1", "Wireless over-ear headphones with noise cancelling", 89.0,
             ["Electronics", "Headphones, Earbuds & Accessories", "Headphones", "Over-Ear Headphones"], "Sony"),
    _product("E2", "Premium noise cancelling headphones", 349.0,
             ["Electronics", "Headphones, Earbuds & Accessories", "Headphones", "Over-Ear Headphones"], "Bose"),
    _product("E3", "Portable bluetooth speaker waterproof", 59.0,
             ["Electronics", "Portable Audio & Video", "Portable Speakers & Docks"], "JBL"),
    _product("E4", "Sony MDR-ZX110AP wired on-ear headphones", 18.0,
             ["Electronics", "Headphones, Earbuds & Accessories", "Headphones", "On-Ear Headphones"], "Sony"),
    _product("E5", "Mini bluetooth speaker for shower", 19.0, [], "Tribit", category="electronics"),
    _product("W1", "3-Year headphones protection plan", 9.0,
             ["Electronics", "Electronics Warranties"], "Asurion"),
    _product("B1", "Hydrating face moisturizer cream for dry skin, refillable jar, 1.7 oz", 24.0,
             ["Beauty & Personal Care", "Skin Care", "Face", "Creams & Moisturizers"],
             eco="Seller states: Comes in a refillable glass jar."),
    _product("B3", "Hydrating face moisturizer cream for dry skin, refillable jar, 3.4 oz", 38.0,
             ["Beauty & Personal Care", "Skin Care", "Face", "Creams & Moisturizers"],
             eco="Seller states: Comes in a refillable glass jar."),
    _product("B2", "Daily face moisturizer with SPF", 15.0,
             ["Beauty & Personal Care", "Skin Care", "Face", "Creams & Moisturizers"]),
]


class RetrieverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        root = Path(cls.folder.name)
        products = root / "products.jsonl"
        products.write_text("".join(json.dumps(p) + "\n" for p in PRODUCTS))
        cls.count = build_index(PRODUCTS, root / "index", fake_embed, batch_size=2)
        cls.paths = (root / "index", products)
        cls.retriever = CatalogRetriever(root / "index", products, fake_embed, min_similarity=0.0)

    @classmethod
    def tearDownClass(cls):
        # Release the native Chroma handles before deleting files on Windows.
        # open_collection returns Collection objects and retains the shared native
        # system. Stop this temporary system only; other test indexes stay intact.
        cls.retriever.collection._client._system.stop()
        cls.folder.cleanup()

    def ids(self, query, mode="hybrid", **constraints):
        return [p["id"] for p in self.retriever.search(query, Constraints(**constraints), mode=mode)]

    def test_indexes_every_product(self):
        self.assertEqual(self.count, len(PRODUCTS))

    def test_metadata_is_scalar_and_skips_missing_values(self):
        meta = chroma_metadata(PRODUCTS[4])
        self.assertNotIn("price_per_unit", meta)
        self.assertFalse(meta["has_eco_evidence"])
        self.assertTrue(all(isinstance(v, (str, int, float, bool)) for v in meta.values()))

    def test_vector_search_ranks_relevant_product_first(self):
        self.assertEqual(self.ids("waterproof bluetooth speaker")[0], "E3")

    def test_budget_filter(self):
        self.assertNotIn("E2", self.ids("noise cancelling headphones", budget_usd=100))

    def test_brand_filter_is_case_insensitive_and_accepts_sub_brands(self):
        self.assertEqual(self.ids("headphones", brand="bose"), ["E2"])
        self.assertEqual(self.ids("speaker", brand="tribit audio"), ["E5"])

    def test_narrow_category_matches_path_and_is_reported(self):
        results = self.retriever.search("audio", Constraints(category="headphones"))
        self.assertEqual({p["id"] for p in results}, {"E1", "E2", "E4"})
        self.assertTrue(all(p["category"] == "electronics" for p in results))

    def test_product_type_ignores_shared_parent_label(self):
        # Every headphone path includes "Headphones, Earbuds & Accessories"; none here are earbuds.
        self.assertEqual(self.ids("headphones", product_type="earbud headphones"), [])
        self.assertEqual(set(self.ids("headphones", product_type="over-ear headphones")), {"E1", "E2"})

    def test_pathless_product_type_match_is_recorded_for_the_critic(self):
        from mock_tools import matches

        constraints = Constraints(category="speakers", product_type="bluetooth speaker")
        results = self.retriever.search("bluetooth speaker", constraints)
        pathless = next(p for p in results if p["id"] == "E5")
        self.assertEqual(pathless["category_path"], ["speakers", "bluetooth speaker"])
        self.assertTrue(matches(pathless, constraints))

    def test_connectivity_filter(self):
        self.assertEqual(self.ids("headphones", category="headphones", connectivity="wireless"), ["E1"])
        self.assertEqual(self.ids("headphones", category="headphones", connectivity="wired"), ["E4"])

    def test_broad_category_and_eco_filter(self):
        ids = self.ids("moisturizer", category="beauty & personal care", eco_friendly=True)
        self.assertEqual(len(ids), 1)  # B1 and B3 are size variants, so only one is kept.
        self.assertIn(ids[0], {"B1", "B3"})

    def test_graph_accepts_retriever_results(self):
        from agent import build_graph

        with patch.dict(os.environ, {"AGENT_LLM_MODEL": ""}):
            graph = build_graph({"rag.search": lambda q, c: self.retriever.search(q, c)})
            result = graph.invoke({"user_query": "Recommend headphones under $100"})
        self.assertEqual({p["id"] for p in result["products"]}, {"E1", "E4"})
        self.assertIn("critic: passed", result["execution_steps"])
        self.assertTrue(all(c["source"].startswith("https://www.amazon.com/dp/") for c in result["citations"]))

    def test_keyword_search_finds_exact_model_number(self):
        self.assertEqual(self.ids("MDR-ZX110AP", mode="sparse")[0], "E4")
        self.assertEqual(self.ids("MDR-ZX110AP")[0], "E4")

    def test_title_fallback_when_category_path_is_missing(self):
        results = self.retriever.search("bluetooth speaker", Constraints(category="speakers"))
        pathless = next(p for p in results if p["id"] == "E5")
        self.assertEqual(pathless["category_path"], ["speakers"])

    def test_service_listings_are_excluded(self):
        self.assertNotIn("W1", self.ids("headphones protection plan"))

    def test_similarity_threshold_returns_nothing_for_unrelated_query(self):
        strict = CatalogRetriever(*self.paths, fake_embed, min_similarity=0.5)
        self.assertEqual(strict.search("gasoline lawn mower", Constraints()), [])
        self.assertTrue(strict.search("portable bluetooth speaker waterproof", Constraints()))


if __name__ == "__main__":
    unittest.main()
