import json
import os
import unittest
from unittest.mock import patch

import httpx
from openai import OpenAI

from agent import build_graph, run_agent


class AgentTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"AGENT_LLM_MODEL": "", "RAG_BACKEND": "mock"})
        env.start()
        self.addCleanup(env.stop)

    def test_catalog_workflow_filters_and_cites_mock_products(self):
        result = run_agent("Recommend Demo Aural headphones under $100.")
        self.assertEqual(set(result), {
            "user_query", "intent", "constraints", "plan", "products",
            "answer", "citations", "comparisons", "execution_steps",
        })
        self.assertEqual(result["comparisons"], [])
        self.assertEqual(result["intent"], "product_search")
        self.assertEqual(result["constraints"]["budget_usd"], 100)
        self.assertEqual(result["plan"]["tool"], "rag.search")
        self.assertEqual(result["plan"]["tools"], ["rag.search"])
        self.assertEqual([product["id"] for product in result["products"]], ["demo-101"])
        self.assertTrue(result["products"][0]["is_mock"])
        self.assertEqual(result["citations"][0]["source"], "mock:rag.search:demo-101")
        self.assertIn("Mock product", result["answer"])
        self.assertIn("[P1]", result["answer"])
        self.assertEqual(result["execution_steps"], [
            "router", "planner", "tool_execution: rag.search (mock)", "answerer", "critic: passed",
        ])

    def test_current_price_query_uses_mock_web(self):
        result = run_agent("Find current deals on laptops under $1,000.")
        self.assertEqual(result["plan"]["tool"], "web.search")
        self.assertEqual(result["plan"]["tools"], ["web.search"])
        self.assertEqual(result["products"][0]["id"], "demo-202")
        self.assertTrue(result["citations"][0]["is_mock"])

    def test_dual_search_requires_both_sources(self):
        result = run_agent("Compare our catalog and online prices for headphones under $100.")
        self.assertEqual(result["plan"]["tools"], ["rag.search", "web.search"])
        self.assertIsNone(result["plan"]["tool"])
        self.assertEqual([p["id"] for p in result["products"]], ["demo-101", "demo-201"])
        self.assertEqual([c["tool"] for c in result["citations"]], ["rag.search", "web.search"])
        self.assertIn("(rag.search)", result["answer"])
        self.assertIn("(web.search)", result["answer"])
        self.assertEqual(result["execution_steps"][2:5], [
            "tool_execution: rag.search (mock)", "tool_execution: web.search (mock)",
            "reconciler: 0 matched, 0 price conflicts",
        ])
        # Different models from the same brand stay separate rows.
        self.assertEqual([row["flags"] for row in result["comparisons"]], [["catalog_price_only"], ["web_only"]])

        for query in (
            "Find current headphone prices in our catalog.",
            "Compare headphone prices in our private catalog, not on the web.",
        ):
            with self.subTest(query=query):
                self.assertEqual(run_agent(query)["plan"]["tools"], ["rag.search"])

    def test_cleaning_matches_type_budget_and_eco_evidence(self):
        result = run_agent("Recommend an eco-friendly stainless-steel cleaner under $15.")
        self.assertEqual(result["constraints"]["category"], "cleaning products")
        self.assertEqual(result["constraints"]["product_type"], "stainless-steel cleaner")
        self.assertTrue(result["constraints"]["eco_friendly"])
        self.assertEqual(result["constraints"]["budget_usd"], 15)
        self.assertEqual([p["id"] for p in result["products"]], ["demo-105"])
        self.assertIn("refill pouch", result["answer"])
        self.assertTrue(result["products"][0]["is_mock"])
        self.assertEqual(result["products"][0]["title"], result["products"][0]["name"])

        cheaper = run_agent("Recommend an eco-friendly stainless steel cleaner under $10.")
        self.assertEqual(cheaper["products"], [])
        self.assertEqual(cheaper["citations"], [])
        standard = run_agent("Recommend a stainless steel cleaner under $10.")
        self.assertEqual([p["id"] for p in standard["products"]], ["demo-107"])
        self.assertNotIn("Source note", standard["answer"])

    def test_no_match_and_out_of_scope(self):
        result = run_agent("Find Sony headphones under $50.")
        self.assertEqual(result["products"], [])
        self.assertEqual(result["citations"], [])
        self.assertIn("no products", result["answer"])
        self.assertIsNone(run_agent("Tell me a joke")["plan"]["tool"])
        self.assertIsNone(run_agent("Recommend a watch")["plan"]["tool"])

    def test_configured_llm_route(self):
        def respond(request):
            body = json.loads(request.content)
            self.assertEqual(request.url.path, "/v1/chat/completions")
            self.assertEqual(body["model"], "test-model")
            self.assertEqual(body["response_format"]["type"], "json_schema")
            route = {
                "intent": "product_search",
                "constraints": {"budget_usd": 100, "brand": None, "category": "speakers"},
                "needs_live_web": True,
                "needs_both_sources": False,
                "needs_clarification": False,
            }
            return httpx.Response(200, json={
                "id": "test-completion", "object": "chat.completion", "created": 0,
                "model": "test-model",
                "choices": [{
                    "index": 0, "finish_reason": "stop",
                    "message": {"role": "assistant", "content": json.dumps(route)},
                }],
            })

        for query, tool in (
            ("What can I get for sound outdoors today?", "web.search"),
            ("Find speakers under $100 in our catalog.", "rag.search"),
        ):
            with self.subTest(query=query):
                client = OpenAI(api_key="test-key", http_client=httpx.Client(
                    transport=httpx.MockTransport(respond)
                ))
                with (
                    patch.dict(os.environ, {"AGENT_LLM_MODEL": "test-model"}),
                    patch("agent.OpenAI", return_value=client),
                ):
                    result = run_agent(query)
                self.assertEqual(result["plan"]["tool"], tool)
                if tool == "web.search":
                    self.assertEqual(result["products"][0]["id"], "demo-203")

    def test_custom_tool_and_critic(self):
        def catalog(query, constraints):
            self.assertIn("headphones", query)
            self.assertEqual(constraints.budget_usd, 100)
            return [{
                "id": "too-expensive", "name": "Example Product", "brand": "Example",
                "category": "headphones", "price_usd": 200, "source": "https://example.com/item",
                "is_mock": False,
            }]

        graph = build_graph({"rag.search": catalog})
        state = graph.invoke({"user_query": "Find headphones under $100"})
        self.assertEqual(state["products"], [])
        self.assertEqual(state["citations"], [])
        self.assertNotIn("Example Product", state["answer"])
        self.assertEqual(state["execution_steps"][-1], "critic: corrected")

    def test_both_adapters_preserve_metadata_and_source_prices(self):
        item = {
            "id": "shared-cleaner", "title": "Example Cleaner", "brand": "Example",
            "category": "cleaning products", "price_usd": 10, "rating": 4.5,
            "ingredients": ["water"], "product_type": "stainless-steel cleaner",
            "document_id": "cleaner-doc", "eco_evidence": "Refill listed in the source.",
            "is_mock": False,
        }

        def catalog(query, constraints):
            self.assertTrue(constraints.eco_friendly)
            return [item, {**item, "id": "no-evidence", "eco_evidence": None}]

        def web(query, constraints):
            self.assertEqual(constraints.product_type, "stainless-steel cleaner")
            return [{**item, "price_usd": 12, "source_url": "https://example.com/cleaner"}]

        graph = build_graph({"rag.search": catalog, "web.search": web})
        result = graph.invoke({
            "user_query": "Compare our catalog and web prices for an eco-friendly stainless steel cleaner.",
        })
        self.assertEqual([p["price_usd"] for p in result["products"]], [10, 12])
        self.assertEqual(result["products"][0]["ingredients"], ["water"])
        self.assertEqual(result["products"][0]["rating"], 4.5)
        self.assertEqual(result["products"][0]["document_id"], "cleaner-doc")
        self.assertEqual([c["source"] for c in result["citations"]], [
            "document:cleaner-doc", "https://example.com/cleaner",
        ])
        self.assertNotIn("Mock product", result["answer"])
        self.assertEqual(result["execution_steps"][-1], "critic: corrected")

    def test_reconciler_merges_matched_products_and_flags_price_gaps(self):
        def catalog(query, constraints):
            return [{"id": "B07TRQ9JSH", "title": "JBL Charge 4 Waterproof Portable Bluetooth Speaker",
                     "brand": "JBL", "category": "electronics",
                     "category_path": ["Electronics", "Portable Bluetooth Speakers"], "price_usd": 99.95,
                     "price_source": "Amazon Reviews 2023 metadata snapshot",
                     "source_url": "https://www.amazon.com/dp/B07TRQ9JSH", "is_mock": False}]

        def web(query, constraints):
            return [{"id": "web-1", "title": "JBL Charge 4 Portable Speaker", "brand": "JBL",
                     "category": "speakers", "price_usd": 69.99,
                     "source_url": "https://retailer.example/charge-4", "is_mock": False}]

        graph = build_graph({"rag.search": catalog, "web.search": web})
        result = graph.invoke({"user_query": "Compare our catalog and online prices for speakers under $150."})
        [row] = result["comparisons"]
        self.assertEqual((row["catalog_id"], row["web_id"], row["match_method"]),
                         ("B07TRQ9JSH", "web-1", "model_number"))
        self.assertEqual(row["effective_price_usd"], 69.99)
        self.assertIn("price_gap", row["flags"])
        self.assertIn("reconciler: 1 matched, 1 price conflicts", result["execution_steps"])
        self.assertEqual(result["answer"].count("\n"), 0)  # One line for the matched pair.
        self.assertIn("catalog $99.95 USD (catalog price, 2023 data) [P1]; live $69.99 USD [P2]", result["answer"])
        self.assertIn("differs from the catalog price by 30%", result["answer"])
        self.assertEqual(result["execution_steps"][-1], "critic: passed")

    def test_critic_drops_catalog_product_over_budget_at_live_price(self):
        def catalog(query, constraints):
            return [{"id": "B099V8GPR4", "title": "JBL Flip 4 Bluetooth Speaker", "brand": "JBL",
                     "category": "speakers", "price_usd": 82.95, "source": "catalog:B099V8GPR4", "is_mock": False}]

        def web(query, constraints):
            return [{"id": "web-2", "title": "JBL Flip 4 Speaker", "brand": "JBL", "category": "speakers",
                     "price_usd": 109.0, "source_url": "https://retailer.example/flip-4", "is_mock": False}]

        graph = build_graph({"rag.search": catalog, "web.search": web})
        result = graph.invoke({"user_query": "Compare our catalog and online prices for speakers under $100."})
        self.assertEqual(result["products"], [])
        self.assertIn("over_budget_at_live_price", result["comparisons"][0]["flags"])
        self.assertEqual(result["execution_steps"][-1], "critic: corrected")

    def test_critic_accepts_narrow_category_in_category_path(self):
        def catalog(query, constraints):
            return [{"id": "B00PKTU83U", "title": "Sony MDR-ZX110AP Headphones", "brand": "Sony",
                     "category": "electronics",
                     "category_path": ["Electronics", "Headphones, Earbuds & Accessories", "On-Ear Headphones"],
                     "price_usd": 18.25, "source_url": "https://www.amazon.com/dp/B00PKTU83U", "is_mock": False}]

        result = build_graph({"rag.search": catalog}).invoke({"user_query": "Recommend headphones under $50"})
        self.assertEqual([p["id"] for p in result["products"]], ["B00PKTU83U"])
        self.assertEqual(result["execution_steps"][-1], "critic: passed")

    def test_offline_router_knows_catalog_categories_and_brands(self):
        cases = {
            "Recommend a face moisturizer under $20": ("moisturizers", None),
            "Find a CeraVe serum": ("serums", "cerave"),
            "I need a sunscreen for the beach": ("sunscreens", None),
            "Recommend a Philips Norelco electric shaver": ("shavers", "philips norelco"),
            "Find a smartwatch under $200": ("smartwatches", None),
            "Recommend a wireless mouse": ("mice", None),
        }
        for query, (category, brand) in cases.items():
            with self.subTest(query=query):
                result = run_agent(query)
                self.assertEqual(result["constraints"]["category"], category)
                self.assertEqual(result["constraints"]["brand"], brand)
                self.assertEqual(result["plan"]["tools"], ["rag.search"])

    def test_router_extracts_headphone_type_and_connectivity(self):
        result = run_agent("I need wireless earbuds with noise canceling for under $100.")
        constraints = result["constraints"]
        self.assertEqual(constraints["category"], "headphones")
        self.assertEqual(constraints["product_type"], "earbud headphones")
        self.assertEqual(constraints["connectivity"], "wireless")
        self.assertEqual(constraints["budget_usd"], 100)
        self.assertIsNone(run_agent("Wired or wireless over-ear headphones")["constraints"]["connectivity"])
        self.assertEqual(run_agent("Sony over-ear headphones")["constraints"]["product_type"], "over-ear headphones")

    def test_free_form_model_product_type_is_canonicalized(self):
        from agent import _normalize_constraints
        from mock_tools import Constraints

        normalized = _normalize_constraints(
            "bluetooth earbuds please",
            Constraints(category="electronics", product_type="wireless earbuds"),
        )
        self.assertEqual(normalized.product_type, "earbud headphones")
        self.assertEqual(normalized.category, "headphones")
        self.assertEqual(normalized.connectivity, "wireless")
        cleaner = _normalize_constraints("glass cleaner for in-ear monitors", Constraints(
            category="cleaning products", product_type="glass cleaner"))
        self.assertEqual(cleaner.product_type, "glass cleaner")

    def test_critic_drops_wrong_headphone_type_and_wired_products(self):
        # Every Amazon headphone path contains "Headphones, Earbuds & Accessories".
        parent = ["Electronics", "Headphones, Earbuds & Accessories", "Headphones & Earbuds"]

        def catalog(query, constraints):
            return [
                {"id": "B07X6KGF9R", "title": "Sony MDRZX110NC Noise Cancelling Headphones", "brand": "Sony",
                 "category": "electronics", "category_path": [*parent, "Over-Ear Headphones"],
                 "product_type": "over-ear headphones", "features": ["Connectivity Technology: Wired"],
                 "price_usd": 17.66, "source_url": "https://www.amazon.com/dp/B07X6KGF9R", "is_mock": False},
                {"id": "WIRED-BUDS", "title": "Amazon Basics In-Ear Wired Earbuds, No Wireless Technology",
                 "brand": "Amazon Basics", "category": "electronics",
                 "category_path": [*parent, "Earbud Headphones"], "product_type": "earbud headphones",
                 "price_usd": 9.0, "source_url": "https://www.amazon.com/dp/WIRED", "is_mock": False},
                {"id": "B07RGZ5NKS", "title": "TOZO T10 Bluetooth 5.3 Wireless Earbuds", "brand": "TOZO",
                 "category": "electronics", "category_path": [*parent, "Earbud Headphones"],
                 "product_type": "earbud headphones",
                 "price_usd": 25.99, "source_url": "https://www.amazon.com/dp/B07RGZ5NKS", "is_mock": False},
            ]

        result = build_graph({"rag.search": catalog}).invoke(
            {"user_query": "I need wireless earbuds with noise canceling for under $100."})
        self.assertEqual([p["id"] for p in result["products"]], ["B07RGZ5NKS"])
        self.assertEqual(result["execution_steps"][-1], "critic: corrected")

    def test_backend_selection(self):
        from agent import default_search_tools

        with patch.dict(os.environ, {"RAG_BACKEND": "mock"}):
            self.assertEqual(default_search_tools(), {})
        with patch.dict(os.environ, {"RAG_BACKEND": "auto", "RAG_INDEX_DIR": "/nonexistent/index"}):
            self.assertEqual(default_search_tools(), {})
        with patch.dict(os.environ, {"RAG_BACKEND": "catalog"}):
            self.assertEqual(list(default_search_tools()), ["rag.search"])
        with patch.dict(os.environ, {"RAG_BACKEND": "elsewhere"}), self.assertRaises(ValueError):
            default_search_tools()

    def test_blank_query(self):
        with self.assertRaises(ValueError):
            run_agent("  ")


if __name__ == "__main__":
    unittest.main()
