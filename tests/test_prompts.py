"""Keep prompts/README.md (graded prompt disclosure) in sync with the prompts in code."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DISCLOSURE = (ROOT / "prompts" / "README.md").read_text(encoding="utf-8")


def _flat(text: str) -> str:
    # Markdown blockquotes wrap lines; compare on collapsed whitespace.
    return re.sub(r"\s+", " ", text.replace("\n> ", " ")).strip()


class PromptDisclosureTest(unittest.TestCase):
    def assertDisclosed(self, prompt: str) -> None:
        self.assertIn(_flat(prompt), _flat(DISCLOSURE), "prompts/README.md is out of date")

    def test_router_system_prompt(self):
        from agent import ROUTER_SYSTEM_PROMPT
        self.assertDisclosed(ROUTER_SYSTEM_PROMPT)

    def test_tts_instruction(self):
        from betty_integration.speech import VOICE_INSTRUCTIONS
        self.assertDisclosed(VOICE_INSTRUCTIONS)

    def test_evaluation_role_and_goal(self):
        from betty_integration.evaluate import GOAL, ROLE
        self.assertDisclosed(ROLE)
        self.assertDisclosed(GOAL)


if __name__ == "__main__":
    unittest.main()
