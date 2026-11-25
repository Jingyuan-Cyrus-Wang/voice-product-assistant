"""Measure catalog-to-web matching accuracy on labeled scenarios.

    python -m rag.eval_reconcile        # writes data/eval/reconcile_report.md

Each web listing is labeled with the catalog product it refers to, or null. A
predicted match is correct only when it names the labeled product.
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from rag.index import DEFAULT_PRODUCTS, load_products
from rag.reconcile import reconcile

DEFAULT_SCENARIOS = Path("data/eval/reconcile_scenarios.json")


def evaluate(scenarios: list[dict], products: dict[str, dict]) -> dict:
    counts = Counter()
    rows = []
    for scenario in scenarios:
        catalog = [products[pid] for pid in scenario["catalog_ids"]]
        web = [{k: v for k, v in listing.items() if k != "expected"} | {"id": f"web-{i}", "category": "",
                                                                         "is_mock": True}
               for i, listing in enumerate(scenario["web"])]
        predicted = {c["web"]["id"]: c for c in reconcile(catalog, web) if c["web"] is not None}
        for i, listing in enumerate(scenario["web"]):
            comparison = predicted[f"web-{i}"]
            got = comparison["catalog"]["id"] if comparison["catalog"] else None
            expected = listing["expected"]
            if got and got == expected:
                outcome = "true_match"
            elif got:
                outcome = "wrong_match"
            elif expected:
                outcome = "missed_match"
            else:
                outcome = "true_no_match"
            counts[outcome] += 1
            rows.append({"scenario": scenario["id"], "web_title": listing["title"], "expected": expected,
                         "predicted": got, "method": comparison["match_method"], "outcome": outcome})
    predicted_matches = counts["true_match"] + counts["wrong_match"]
    actual_matches = counts["true_match"] + counts["missed_match"]
    summary = {
        "listings": sum(counts.values()),
        **counts,
        "precision": counts["true_match"] / predicted_matches if predicted_matches else None,
        "recall": counts["true_match"] / actual_matches if actual_matches else None,
        "accuracy": (counts["true_match"] + counts["true_no_match"]) / max(sum(counts.values()), 1),
    }
    return {"summary": summary, "rows": rows}


def report(result: dict) -> str:
    s = result["summary"]
    text = ("# Catalog-to-web matching evaluation\n\n"
            "Web listings are synthetic; catalog products are real. See data/eval/reconcile_scenarios.json.\n\n"
            "| Listings | Precision | Recall | Accuracy | Correct matches | Correct non-matches | Wrong matches | Missed matches |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
            f"| {s['listings']} | {s['precision']:.2f} | {s['recall']:.2f} | {s['accuracy']:.2f} | "
            f"{s.get('true_match', 0)} | {s.get('true_no_match', 0)} | {s.get('wrong_match', 0)} | "
            f"{s.get('missed_match', 0)} |\n\n"
            "| Scenario | Web listing | Expected | Predicted | Method | Outcome |\n| --- | --- | --- | --- | --- | --- |\n")
    for r in result["rows"]:
        outcome = r["outcome"] if r["outcome"] in ("true_match", "true_no_match") else f"**{r['outcome']}**"
        text += (f"| {r['scenario']} | {r['web_title']} | {r['expected'] or '—'} | {r['predicted'] or '—'} | "
                 f"{r['method'] or '—'} | {outcome} |\n")
    return text


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scenarios", type=Path, default=DEFAULT_SCENARIOS)
    parser.add_argument("--products", type=Path, default=DEFAULT_PRODUCTS)
    parser.add_argument("--out", type=Path, default=Path("data/eval"))
    args = parser.parse_args(argv)

    scenarios = json.loads(args.scenarios.read_text(encoding="utf-8"))["scenarios"]
    products = {p["id"]: p for p in load_products(args.products)}
    result = evaluate(scenarios, products)
    text = report(result)
    (args.out / "reconcile_report.md").write_text(text, encoding="utf-8")
    print(text, file=sys.stderr)


if __name__ == "__main__":
    main()
