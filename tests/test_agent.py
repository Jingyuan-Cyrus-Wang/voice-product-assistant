import json
import os
import unittest
from unittest.mock import patch

import httpx
from openai import OpenAI

from agent import build_graph, run_agent


class AgentTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"AGENT_LLM_MODEL": ""})
        env.start()
        self.addCleanup(env.stop)

    def test_catalog_workflow_filters_and_cites_mock_products(self):
        result = run_agent("Recommend Demo Aural headphones under $100.")
        self.assertEqual(set(result), {
            "user_query", "intent", "constraints", "plan", "products",
            "answer", "citations", "execution_steps",
        })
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
        self.assertEqual(result["execution_steps"][2:4], [
            "tool_execution: rag.search (mock)", "tool_execution: web.search (mock)",
        ])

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

        client = OpenAI(api_key="test-key", http_client=httpx.Client(
            transport=httpx.MockTransport(respond)
        ))
        with (
            patch.dict(os.environ, {"AGENT_LLM_MODEL": "test-model"}),
            patch("agent.OpenAI", return_value=client),
        ):
            result = run_agent("What can I get for sound outdoors today?")
        self.assertEqual(result["plan"]["tool"], "web.search")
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

    def test_blank_query(self):
        with self.assertRaises(ValueError):
            run_agent("  ")


if __name__ == "__main__":
    unittest.main()
