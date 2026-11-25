import json
import unittest

from rag.preprocess import collect_reviews, parse_size, select_products, to_record


def _lines(rows):
    return [json.dumps(row).encode() for row in rows]


def _meta(asin, price, rating_number=1, **extra):
    return {"parent_asin": asin, "title": f"Item {asin}", "price": price,
            "rating_number": rating_number, "categories": ["Beauty & Personal Care", "Skin Care"],
            "details": {}, **extra}


class PreprocessTests(unittest.TestCase):
    def test_drops_unpriced_and_keeps_most_reviewed(self):
        rows = [_meta("A", None, 900), _meta("B", 5.0, 10), _meta("C", 7.0, 50),
                _meta("D", "N/A", 999), _meta("E", 0, 999), _meta("F", 3.0, 30)]
        kept, stats = select_products(_lines(rows), max_products=2, max_rows=None)
        self.assertEqual([row["parent_asin"] for row in kept], ["C", "F"])
        self.assertEqual(stats["skipped_unpriced"], 3)

    def test_respects_row_cap(self):
        kept, stats = select_products(_lines([_meta("A", 1.0), _meta("B", 2.0)]), 10, max_rows=1)
        self.assertEqual(len(kept), 1)
        self.assertEqual(stats["scanned"], 1)

    def test_parse_size_normalizes_units(self):
        self.assertEqual(parse_size({"Item Volume": "100 Milliliters"}), {"value": 3.381, "unit": "fl oz"})
        self.assertEqual(parse_size({"Unit Count": "8.0 Fl Oz"}), {"value": 8.0, "unit": "fl oz"})
        self.assertEqual(parse_size({"Unit Count": "50 Count"}), {"value": 50.0, "unit": "count"})
        self.assertIsNone(parse_size({"Unit Count": "1.0 Count"}))
        self.assertIsNone(parse_size({"Size": "Large"}))

    def test_parse_size_from_title(self):
        self.assertEqual(parse_size({}, "Face Wipes, Twin Pack, 2 x 25 ct"), {"value": 50.0, "unit": "count"})
        self.assertEqual(parse_size({}, "Serum 3.4 fl oz (Pack of 2)"), {"value": 6.8, "unit": "fl oz"})
        self.assertEqual(parse_size({}, "Toner, 200ml"), {"value": 6.763, "unit": "fl oz"})
        self.assertIsNone(parse_size({}, "USB-C Cable 6ft, 2 Pack"))
        self.assertEqual(parse_size({"Liquid Volume": "4 Fluid Ounces"}, "Lotion 8 oz"),
                         {"value": 4.0, "unit": "fl oz"})

    def test_collects_most_helpful_verified_reviews(self):
        text = "This works well and the bottle lasts a long time for me."
        reviews = [
            {"parent_asin": "A", "text": text, "helpful_vote": 1, "verified_purchase": True},
            {"parent_asin": "A", "text": text, "helpful_vote": 9, "verified_purchase": True},
            {"parent_asin": "A", "text": text, "helpful_vote": 50, "verified_purchase": False},
            {"parent_asin": "A", "text": "short", "helpful_vote": 99, "verified_purchase": True},
            {"parent_asin": "Z", "text": text, "helpful_vote": 5, "verified_purchase": True},
        ]
        found, _ = collect_reviews(_lines(reviews), {"A"}, per_product=2, max_rows=None)
        self.assertEqual([r["helpful_vote"] for r in found["A"]], [9, 1])
        self.assertNotIn("Z", found)

    def test_record_matches_adapter_contract(self):
        row = _meta("A", 12.0, 5, store="Acme", average_rating=4.5,
                    features=["Refillable glass bottle.", "Gentle formula"],
                    details={"Liquid Volume": "4 Fluid Ounces", "Active Ingredients": "Vitamin_e, Aloe"})
        record = to_record(row, "beauty and personal care", [{"text": "Love it, smells great."}])
        self.assertEqual(record["brand"], "Acme")
        self.assertEqual(record["price_usd"], 12.0)
        self.assertEqual(record["price_per_unit"], {"value": 3.0, "unit": "USD/fl oz"})
        self.assertEqual(record["ingredients"], ["Vitamin e", "Aloe"])
        self.assertIn("Refillable", record["eco_evidence"])
        self.assertEqual(record["product_type"], "skin care")
        self.assertFalse(record["is_mock"])
        self.assertIn("Review: Love it", record["embedding_text"])


if __name__ == "__main__":
    unittest.main()
