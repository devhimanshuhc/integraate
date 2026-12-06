"""Responses in the shape the Messages API returns (Message.model_dump), replayed by
fake transports. Hand-written for tests; nothing here reaches the network."""

import copy
import json
from typing import Any


class ReplayTransport:
    """Returns the responses in order, repeating the last one."""

    def __init__(self, responses: list[dict[str, Any]]) -> None:
        self.responses = list(responses)
        self.sent: list[dict[str, Any]] = []

    def send(self, params: dict[str, Any]) -> dict[str, Any]:
        self.sent.append(copy.deepcopy(params))
        return self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]


class PerItemTransport:
    """One ReplayTransport per item, chosen by the item message that opens the chat."""

    def __init__(self, scripts: dict[str, list[dict[str, Any]]]) -> None:
        self.scripts = {key: ReplayTransport(r) for key, r in scripts.items()}

    def send(self, params: dict[str, Any]) -> dict[str, Any]:
        opening = params["messages"][0]["content"]
        packet = json.loads(opening.split("\n\n", 1)[1])
        target = packet["target"]
        key = target.get("id") or target.get("local_code") or target.get("doc_ref")
        return self.scripts[key].send(params)

    @property
    def sent(self) -> list[dict[str, Any]]:
        return [request for script in self.scripts.values() for request in script.sent]


def response(stop_reason: str, *blocks: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-5-5",
        "content": [{"type": "thinking", "thinking": "", "signature": "sig"}, *blocks],
        "stop_reason": stop_reason,
        "usage": {"input_tokens": 1000, "output_tokens": 100},
    }


def tool_use(name: str, args: dict[str, str], block_id: str = "toolu_1") -> dict:
    return response(
        "tool_use", {"type": "tool_use", "id": block_id, "name": name, "input": args}
    )


def answer(decision: str = "hold", **changes: Any) -> dict[str, Any]:
    body = {
        "decision": decision,
        "reasoning": "December is already booked in the monthly P&L.",
        "evidence": ["adjustments.json:201"],
        "confidence": "medium",
        **changes,
    }
    return response("end_turn", {"type": "text", "text": json.dumps(body)})
