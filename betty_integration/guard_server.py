"""Local MCP bridge to the ProofAgent Nano runtime scan API."""

import os
from typing import Literal

import httpx
from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel

mcp = FastMCP("proofagent-runtime-guard")
NANO_SCAN = "https://nano.proofagent.ai/v1/scan"
Direction = Literal["input", "output"]


class GuardResult(BaseModel):
    action: Literal["allow", "masked", "blocked", "unavailable"]
    text: str | None = None
    provider_action: Literal["PASS", "ALLOW", "FLAG", "MASK", "SANITISE", "SANITIZE",
                             "REVIEW", "GUARDIAN_ALERT", "BLOCK", "UNKNOWN"] | None = None


@mcp.tool(name="proofagent.scan")
def scan(text: str, direction: Direction) -> GuardResult:
    """Inspect a shopping request or reply before handing it to the next stage."""
    key = os.getenv("PROOFAGENT_NANO_API_KEY", "").strip()
    if not key:
        return GuardResult(action="unavailable")
    try:
        response = httpx.post(
            NANO_SCAN, headers={"Authorization": f"Bearer {key}"},
            json={"text": text, "direction": direction}, timeout=12,
        )
        response.raise_for_status()
        payload = response.json()
        action = payload.get("decision", {}).get("action")
        cleaned = (payload.get("text") or {}).get("masked")
        if action in ("PASS", "ALLOW", "FLAG", "MASK", "SANITISE", "SANITIZE"):
            if isinstance(cleaned, str) and cleaned.strip() and cleaned != text:
                return GuardResult(action="masked", text=cleaned, provider_action=action)
            if action in ("PASS", "ALLOW", "FLAG") and (cleaned is None or cleaned == text):
                return GuardResult(action="allow", text=text, provider_action=action)
        if action not in ("PASS", "ALLOW", "FLAG", "MASK", "SANITISE", "SANITIZE",
                          "REVIEW", "GUARDIAN_ALERT", "BLOCK"):
            action = "UNKNOWN"
        return GuardResult(action="blocked", provider_action=action)
    except (httpx.HTTPError, ValueError, AttributeError, TypeError):
        return GuardResult(action="unavailable")


if __name__ == "__main__":
    mcp.run(transport="stdio")
