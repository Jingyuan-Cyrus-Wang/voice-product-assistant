import unittest

from rag.reconcile import asin_from_url, match_score, model_ids, reconcile, reconcile_graph_products


def catalog(pid, title, brand, price):
    return {"id": pid, "title": title, "brand": brand, "category": "electronics", "price_usd": price,
            "price_source": "Amazon Reviews 2023 metadata snapshot", "is_mock": False,
            "source_url": f"https://www.amazon.com/dp/{pid}", "search_tool": "rag.search"}


def web(title, brand, price, url="https://retailer.example/item"):
    return {"id": f"web-{title}", "title": title, "brand": brand, "category": "electronics",
            "price_usd": price, "is_mock": False, "source_url": url, "search_tool": "web.search"}


CHARGE_4 = catalog("B07TRQ9JSH", "JBL Charge 4 - Waterproof Portable Bluetooth Speaker", "JBL", 99.95)
FLIP_5 = catalog("B09MMWM2Y8", "JBL FLIP 5, Waterproof Portable Bluetooth Speaker, Gray", "JBL", 89.95)


class MatchingTests(unittest.TestCase):
    def test_model_ids_ignore_sizes_years_and_generic_specs(self):
        self.assertEqual(model_ids("TOZO T10 Bluetooth 5.3 Earbuds IPX8 (2022 Upgraded)"), {"T10"})
        self.assertEqual(model_ids("Cat-6 Ethernet Cable RJ45 - 3-Foot, 5-Pack"), set())
        self.assertEqual(model_ids("Echo Dot (5th Gen, 2022 release)"), {"GEN5"})
        self.assertEqual(model_ids("Olaplex No. 4C Shampoo"), {"NO4C"})

    def test_asin_in_amazon_url_is_exact_match(self):
        self.assertEqual(asin_from_url("https://www.amazon.com/JBL-Speaker/dp/B07TRQ9JSH?th=1"), "B07TRQ9JSH")
        listing = web("Some speaker", None, 80.0, "https://www.amazon.com/dp/B07TRQ9JSH")
        self.assertEqual(match_score(CHARGE_4, listing), ("asin", 1.0))

    def test_conflicting_model_numbers_never_match(self):
        self.assertIsNone(match_score(CHARGE_4, web("JBL Charge 5 Portable Speaker", "JBL", 139.0)))

    def test_different_brands_never_match(self):
        self.assertIsNone(match_score(CHARGE_4, web("Charge 4 Portable Speaker", "Sony", 50.0)))

    def test_sub_brand_and_variant_words(self):
        shaver = catalog("B0C2625KQX", "Philips Norelco Shaver 3800, Rechargeable", "Philips Norelco", 79.99)
        self.assertEqual(match_score(shaver, web("Philips Shaver 3800 Wet & Dry", "Philips", 69.0))[0],
                         "model_number")
        airpods = catalog("B07PXGQC1Q", "Apple AirPods (2nd Generation) Wireless Earbuds", "Apple", 99.0)
        self.assertIsNone(match_score(airpods, web("Apple AirPods Pro (2nd Generation)", "Apple", 189.0)))

    def test_each_web_listing_is_used_once(self):
        listing = web("JBL Charge 4 Speaker", "JBL", 89.0)
        duplicate = catalog("B000000000", "JBL Charge 4 Portable Speaker (Blue)", "JBL", 95.0)
        results = reconcile([CHARGE_4, duplicate], [listing])
        self.assertEqual(sum(r["web"] is listing for r in results), 1)


class ConflictTests(unittest.TestCase):
    def test_live_price_wins_and_large_gaps_are_flagged(self):
        [row] = reconcile([CHARGE_4], [web("JBL Charge 4 Speaker", "JBL", 59.99)])
        self.assertEqual(row["effective_price_usd"], 59.99)
        self.assertEqual(row["price"]["catalog_usd"], 99.95)
        self.assertEqual(row["price"]["difference_usd"], -39.96)
        self.assertIn("price_gap", row["flags"])

    def test_budget_flip_when_live_price_exceeds_budget(self):
        catalog_item = catalog("B099V8GPR4", "JBL Flip 4 Bluetooth Speaker", "JBL", 82.95)
        [row] = reconcile([catalog_item], [web("JBL Flip 4 Speaker", "JBL", 109.0)], budget_usd=100)
        self.assertFalse(row["within_budget"])
        self.assertIn("over_budget_at_live_price", row["flags"])

    def test_unmatched_products_are_kept_and_labeled(self):
        results = reconcile([FLIP_5], [web("Sony WH-1000XM5 Headphones", "Sony", 329.0)], budget_usd=100)
        self.assertEqual([r["flags"] for r in results], [["catalog_price_only"], ["web_only"]])
        self.assertEqual(results[0]["effective_price_usd"], 89.95)
        self.assertTrue(results[0]["within_budget"])

    def test_graph_products_are_split_by_tool(self):
        rows = reconcile_graph_products([FLIP_5, web("JBL Flip 5 Speaker Gray", "JBL", 79.0)])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["match_method"], "model_number")


if __name__ == "__main__":
    unittest.main()
