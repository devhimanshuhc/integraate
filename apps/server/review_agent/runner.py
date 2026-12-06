"""One conversation per item: the agent reads rows with tools, then answers in the
closed schema. The history is append-only and every response is kept for the record.
"""

import json
from dataclasses import dataclass, field
from typing import Any

from review_agent.items import ReviewItem
from review_agent.prompt import CONFIDENCE_LEVELS, SYSTEM, item_message, output_schema
from review_agent.tools import ReviewContext, run_tool, tool_definitions
from review_agent.transport import Transport

MAX_TOOL_TURNS = 8
MAX_TOKENS = 16000


@dataclass(frozen=True)
class Settings:
    model: str = "claude-opus-5-5"
    effort: str = "medium"


@dataclass(frozen=True)
class Answer:
    decision: str
    reasoning: str
    evidence: tuple[str, ...]
    confidence: str


@dataclass
class Conversation:
    ctx: ReviewContext
    item: ReviewItem
    transport: Transport
    settings: Settings
    messages: list[dict[str, Any]] = field(default_factory=list)
    responses: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.messages.append({"role": "user", "content": item_message(self.item)})

    def request(self) -> dict[str, Any]:
        return {
            "model": self.settings.model,
            "max_tokens": MAX_TOKENS,
            "system": SYSTEM,
            "tools": tool_definitions(),
            "messages": self.messages,
            "output_config": {
                "effort": self.settings.effort,
                "format": {"type": "json_schema", "schema": output_schema(self.item)},
            },
        }

    def tool_results(self, content: list[dict[str, Any]]) -> list[dict[str, Any]]:
        results = []
        for block in content:
            if block.get("type") != "tool_use":
                continue
            text, is_error = run_tool(self.ctx, block["name"], block.get("input"))
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block["id"],
                    "content": text,
                    "is_error": is_error,
                }
            )
        return results

    def ask(self) -> Answer | str:
        """Runs until the agent answers. Returns the answer, or why there is none."""
        for _ in range(MAX_TOOL_TURNS + 1):
            response = self.transport.send(self.request())
            self.responses.append(response)
            content = response.get("content", [])
            self.messages.append({"role": "assistant", "content": content})
            stop = response.get("stop_reason")
            if stop != "tool_use":
                return final_answer(content) if stop == "end_turn" else f"stop {stop}"
            results = self.tool_results(content)
            self.messages.append({"role": "user", "content": results})
        return f"no answer after {MAX_TOOL_TURNS} tool turns"

    def tell(self, text: str) -> None:
        self.messages.append({"role": "user", "content": text})


def final_answer(content: list[dict[str, Any]]) -> Answer | str:
    texts = [b["text"] for b in content if b.get("type") == "text"]
    if not texts:
        return "the final answer has no text block"
    try:
        data = json.loads(texts[-1])
    except json.JSONDecodeError:
        return "the final answer is not JSON"
    return parse_answer(data)


def parse_answer(data: Any) -> Answer | str:
    keys = {"decision", "reasoning", "evidence", "confidence"}
    if not isinstance(data, dict) or set(data) != keys:
        return f"the final answer must have exactly {sorted(keys)}"
    evidence = data["evidence"]
    if not isinstance(evidence, list) or not all(isinstance(e, str) for e in evidence):
        return "evidence must be a list of file:line strings"
    texts = (data["decision"], data["reasoning"], data["confidence"])
    if not all(isinstance(t, str) and t.strip() for t in texts):
        return "decision, reasoning and confidence must be non-empty text"
    if data["confidence"] not in CONFIDENCE_LEVELS:
        return f"confidence must be one of {CONFIDENCE_LEVELS}"
    return Answer(
        data["decision"], data["reasoning"], tuple(evidence), data["confidence"]
    )
