"""Measure catalog retrieval quality and compare dense, sparse, and hybrid modes.

    python -m rag.eval_retrieval                 # writes data/eval/retrieval_report.md

Query types in data/eval/retrieval_queries.jsonl:
- known_item: one specific product should be found (Hit@1, Hit@5, MRR).
- category:   results should belong to a category path (Precision@5); constraints, when
              given, must hold for every result (constraint compliance).
- negative:   nothing in the catalog fits, so the retriever should return no results.
"""

import argparse
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

from mock_tools import Constraints, _label_words, brand_matches, connectivity_matches, product_type_matches
from rag.index import DEFAULT_INDEX, DEFAULT_PRODUCTS, openai_embedder
from rag.retriever import CatalogRetriever, _dedupe_key

DEFAULT_QUERIES = Path("data/eval/retrieval_queries.jsonl")
MODES = ("dense", "sparse", "hybrid")
THRESHOLDS = (0.0, 0.25, 0.30, 0.35, 0.40, 0.45)


def cached(embed):
    cache: dict[str, list[float]] = {}

    def wrapper(texts: list[str]) -> list[list[float]]:
        missing = [t for t in texts if t not in cache]
        if missing:
            cache.update(zip(missing, embed(missing)))
        return [cache[t] for t in texts]

    return wrapper


def _term_matches(term: str, product: dict) -> bool:
    """A term names the product's own type, or exactly names one of its path labels.

    Subset matching against ancestors is too loose for an eval: every Amazon headphone
    sits under "Headphones, Earbuds & Accessories", which contains the words of
    "earbud headphones", so over-ear headphones would count as relevant earbuds.
    """
    if product_type_matches(term, product):
        return True
    wanted = _label_words(term)
    return any(wanted == _label_words(label) for label in product.get("category_path") or [])


def is_relevant(product: dict, terms: list[str]) -> bool:
    return any(_term_matches(term, product) for term in terms)


def complies(product: dict, c: Constraints) -> bool:
    return (
        (c.budget_usd is None or product["price_usd"] <= c.budget_usd)
        and (not c.brand or brand_matches(c.brand, product.get("brand")))
        and (not c.eco_friendly or bool(product.get("eco_evidence")))
        and (not c.product_type or product_type_matches(c.product_type, product))
        and (not c.connectivity or connectivity_matches(c.connectivity, product))
    )


def equivalent_ids(retriever: CatalogRetriever, expected: list[str]) -> set[str]:
    """Expected products plus duplicate listings of them (same brand and leading title words)."""
    keys = {_dedupe_key(retriever.products[pid]) for pid in expected if pid in retriever.products}
    return set(expected) | {pid for pid, r in retriever.products.items() if _dedupe_key(r) in keys}


def evaluate(retriever: CatalogRetriever, queries: list[dict], mode: str, k: int = 5) -> dict:
    rows = []
    for q in queries:
        constraints = Constraints(**q.get("constraints", {}))
        results = retriever.search(q["query"], constraints, k=k, mode=mode)
        ids = [p["id"] for p in results]
        row = {"id": q["id"], "type": q["type"], "query": q["query"], "returned": len(ids),
               "top": [f"{p['title'][:60]} (${p['price_usd']}, sim {p['similarity']})" for p in results[:3]]}
        if q["type"] == "known_item":
            expected = equivalent_ids(retriever, q["expected_ids"])
            rank = next((i + 1 for i, pid in enumerate(ids) if pid in expected), None)
            row.update(rank=rank, hit1=rank == 1, hit5=rank is not None, rr=1 / rank if rank else 0.0)
        elif q["type"] == "category":
            relevant = sum(is_relevant(p, q["relevant_terms"]) for p in results)
            row.update(precision=relevant / k, compliance=all(complies(p, constraints) for p in results))
        else:
            row.update(rejected=not ids)
        rows.append(row)

    def mean(key, kind):
        values = [r[key] for r in rows if r["type"] == kind]
        return sum(values) / len(values) if values else None

    summary = {
        "mode": mode,
        "min_similarity": retriever.min_similarity,
        "hit@1": mean("hit1", "known_item"),
        "hit@5": mean("hit5", "known_item"),
        "mrr": mean("rr", "known_item"),
        "precision@5": mean("precision", "category"),
        "constraint_compliance": mean("compliance", "category"),
        "negatives_rejected": mean("rejected", "negative"),
    }
    return {"summary": summary, "rows": rows}


def _fmt(value) -> str:
    return "—" if value is None else f"{value:.2f}"


def report(mode_runs: list[dict], sweep: list[dict], chosen: dict) -> str:
    header = "| Mode | Min sim | Hit@1 | Hit@5 | MRR | Precision@5 | Constraint compliance | Negatives rejected |\n" \
             "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
    line = lambda s: (f"| {s['mode']} | {s['min_similarity']:.2f} | {_fmt(s['hit@1'])} | {_fmt(s['hit@5'])} | "
                      f"{_fmt(s['mrr'])} | {_fmt(s['precision@5'])} | {_fmt(s['constraint_compliance'])} | "
                      f"{_fmt(s['negatives_rejected'])} |\n")
    text = "# Retrieval evaluation\n\n## Retrieval modes\n\n" + header
    text += "".join(line(run["summary"]) for run in mode_runs)
    text += "\n## Hybrid similarity threshold sweep\n\n" + header + "".join(line(run["summary"]) for run in sweep)
    text += f"\n## Per-query results (hybrid, min similarity {chosen['summary']['min_similarity']:.2f})\n\n"
    text += "| Query | Type | Result | Top results |\n| --- | --- | --- | --- |\n"
    for r in chosen["rows"]:
        if r["type"] == "known_item":
            outcome = f"rank {r['rank']}" if r["rank"] else "**missed**"
        elif r["type"] == "category":
            outcome = f"P@5 {r['precision']:.2f}" + ("" if r["compliance"] else " **constraint violated**")
        else:
            outcome = "rejected" if r["rejected"] else f"**returned {r['returned']}**"
        top = "<br>".join(t.replace("|", "/") for t in r["top"]) or "(none)"
        text += f"| {r['query']} | {r['type']} | {outcome} | {top} |\n"
    return text


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--queries", type=Path, default=DEFAULT_QUERIES)
    parser.add_argument("--index", type=Path, default=DEFAULT_INDEX)
    parser.add_argument("--products", type=Path, default=DEFAULT_PRODUCTS)
    parser.add_argument("--out", type=Path, default=Path("data/eval"))
    args = parser.parse_args(argv)

    load_dotenv()
    queries = [json.loads(line) for line in open(args.queries, encoding="utf-8") if line.strip()]
    retriever = CatalogRetriever(args.index, args.products, cached(openai_embedder()))
    chosen_threshold = retriever.min_similarity

    mode_runs = [evaluate(retriever, queries, mode) for mode in MODES]
    sweep = []
    for threshold in THRESHOLDS:
        retriever.min_similarity = threshold
        sweep.append(evaluate(retriever, queries, "hybrid"))
    chosen = next(run for run in sweep if run["summary"]["min_similarity"] == chosen_threshold)

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "retrieval_results.json").write_text(
        json.dumps({"modes": mode_runs, "threshold_sweep": sweep}, indent=2) + "\n", encoding="utf-8")
    text = report(mode_runs, sweep, chosen)
    (args.out / "retrieval_report.md").write_text(text, encoding="utf-8")
    print(text.split("\n## Per-query")[0], file=sys.stderr)


if __name__ == "__main__":
    main()
