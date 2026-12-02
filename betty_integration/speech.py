"""Create an approximately fifteen-second spoken recommendation."""

import os
import re

from dotenv import load_dotenv
from openai import OpenAI

CITATION = re.compile(r"\[P\d+\]")
VOICE_INSTRUCTIONS = "Speak clearly at a brisk conversational pace. Read prices naturally."


def spoken_summary(result):
    answer = CITATION.sub("", result["answer"]).strip()
    if not answer:
        raise ValueError("Cannot speak an empty answer.")
    if len(answer.split()) <= 29 and "http" not in answer.lower() and "\n" not in answer:
        return answer
    products = result.get("products", [])
    if not products:
        first_sentence = re.split(r"(?<=[.!?])\s+", answer, maxsplit=1)[0]
        if len(first_sentence.split()) <= 20 and "http" not in first_sentence.lower():
            return first_sentence + " See the full answer on screen."
        return "Please see my full answer on screen."
    first = products[0]
    if set(result.get("plan", {}).get("tools", [])) == {"rag.search", "web.search"}:
        cited_web_ids = {row["product_id"] for row in result.get("citations", []) if row["tool"] == "web.search"}
        catalog = {row["id"]: row for row in products if row.get("search_tool") == "rag.search"}
        for comparison in result.get("comparisons", []):
            product = catalog.get(comparison["catalog_id"])
            live_price = comparison["price_live_usd"]
            if product and comparison["web_id"] in cited_web_ids and live_price is not None:
                origin = "The demo listing shows" if product.get("is_mock") else "The online listing shows"
                title = product["title"].strip()
                label = title if len(title.split()) <= 12 else "the matched item"
                return f"{origin} {label} at ${live_price:,.2f}. See both prices on screen."
        return "I found listings, but could not verify a same-model price match. See the separate sources on screen."
    title = first["title"].strip()
    if len(title.split()) > 12:
        return "I found a product option. See the product details and sources on screen."
    tool = first.get("search_tool")
    origin = "The online listing shows" if tool == "web.search" else "The catalog lists"
    if first.get("is_mock"):
        origin = "The demo lists"
    return f"{origin} {title} at ${first['price_usd']:,.2f}. See the sources on screen."


def synthesize(result, *, client=None):
    load_dotenv(".env")
    text = spoken_summary(result)
    if client is None and not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("Set OPENAI_API_KEY to generate the MP3.")
    if client is None:
        with OpenAI(timeout=25, max_retries=1) as api:
            return synthesize(result, client=api)
    audio = client.audio.speech.create(
        model=os.getenv("TTS_MODEL", "gpt-4o-mini-tts"),
        voice=os.getenv("TTS_VOICE", "marin"),
        input=text,
        instructions=VOICE_INSTRUCTIONS,
        response_format="mp3",
    ).read()
    if not audio:
        raise RuntimeError("The speech service returned empty audio.")
    return text, audio
