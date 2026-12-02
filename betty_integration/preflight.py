"""Check the integrated checkout before making paid provider requests."""

import argparse
import json
import os

from dotenv import load_dotenv

from .app import connect_search, open_assistant
from .search import load_catalog_search, team_catalog_search
from pathlib import Path

COMPARISON = "Compare our catalog and online prices for wireless earbuds under $100."


def main():
    load_dotenv(".env")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", action="store_true", help="Run the offline two-tool smoke test.")
    parser.add_argument("--catalog-query", help="Call only the configured catalog through MCP.")
    args = parser.parse_args()
    if args.fixture and args.catalog_query:
        parser.error("Use --catalog-query separately to check the team's real catalog.")
    if args.fixture:
        os.environ["AGENT_LLM_MODEL"] = ""
        with open_assistant(fixture=True) as assistant:
            result = assistant.run(query=COMPARISON)
        names = [tool["name"] for tool in result["tool_calls"]]
        if names != ["rag.search", "web.search"] or len(result["citations"]) != 2:
            raise SystemExit("The fixture comparison failed to call both tools and produce two citations.")
        print(json.dumps({"mode": "fixture", "tools": names, "citations": result["citations"]}, indent=2))
        return
    for name in ("OPENAI_API_KEY", "SERPER_API_KEY"):
        print(f"{name}: {'configured' if os.getenv(name, '').strip() else 'missing'}")
    catalog_ready = False
    try:
        if load_catalog_search() is team_catalog_search:
            from rag.index import DEFAULT_INDEX, DEFAULT_PRODUCTS

            for variable, default, check in (
                ("RAG_INDEX_DIR", DEFAULT_INDEX, Path.is_dir),
                ("RAG_PRODUCTS_PATH", DEFAULT_PRODUCTS, Path.is_file),
            ):
                path = Path(os.getenv(variable) or default)
                if not check(path):
                    raise FileNotFoundError(path)
        catalog_ready = True
        print("Catalog callable: importable")
    except Exception as exc:
        print(f"Catalog data/adapter: unavailable ({type(exc).__name__})")
        if isinstance(exc, FileNotFoundError):
            print(f"Missing catalog path: {exc}")
    with connect_search() as (call, schemas):
        print(f"MCP discovery: {', '.join(sorted(schemas))}")
        if args.catalog_query:
            if not catalog_ready:
                raise SystemExit("Set CATALOG_SEARCH_FUNCTION before running a catalog query.")
            products = call("rag.search", args.catalog_query, {})
            real = [row for row in products if not row.get("is_mock")]
            if not real or len(real) != len(products):
                raise SystemExit("The catalog check requires at least one result and no fixture rows.")
            print(f"Catalog query: {len(real)} real priced results with document IDs")


if __name__ == "__main__":
    main()
