"""The runner against responses in the API's shape, replayed; no network, no SDK."""

import copy
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from consolidation.pack import DEFAULT_DATA_DIR
from review_agent.items import ReviewItem, review_items
from review_agent.prompt import prompt_sha256
from review_agent.runner import MAX_TOOL_TURNS, Answer, Conversation, Settings
from review_agent.tools import load_context
from review_agent.transport import KEY_NAME, MissingApiKeyError, load_api_key

CONTEXT = load_context(DEFAULT_DATA_DIR)
ITEMS = {(i.target.kind, i.target.key): i for i in review_items(CONTEXT)}
JE012 = ITEMS[("journal", ("JE-012",))]


class ReplayTransport:
    def __init__(self, responses: list[dict[str, Any]]) -> None:
        self.responses = list(responses)
        self.sent: list[dict[str, Any]] = []

    def send(self, params: dict[str, Any]) -> dict[str, Any]:
        self.sent.append(copy.deepcopy(params))
        return self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]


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


def converse(item: ReviewItem, responses: list[dict]) -> tuple[Any, ReplayTransport]:
    transport = ReplayTransport(responses)
    conversation = Conversation(CONTEXT, item, transport, Settings())
    return conversation.ask(), transport


def test_items_on_the_pack() -> None:
    assert sorted((k, r.rule) for k, r in ITEMS.items()) == [
        (("intercompany", ("INV-US-2257",)), "ic.booking_rate_outlier"),
        (("journal", ("JE-012",)), "journal.period_already_booked"),
        (("journal", ("JE-018",)), "journal.period_already_booked"),
        (("journal", ("JE-019",)), "journal.duplicate"),
        (("journal", ("JE-020",)), "journal.period_already_booked"),
        (("mapping", ("IN", "IN-GST-ITC")), "journal.account_unknown"),
        (("mapping", ("UK", "2310")), "mapping.name_matches_other_group_account"),
    ]


def test_mapping_choices_are_closed_lists_of_real_accounts() -> None:
    gst = ITEMS[("mapping", ("IN", "IN-GST-ITC"))]
    uk_2310 = ITEMS[("mapping", ("UK", "2310"))]
    codes = set(CONTEXT.inputs.group_accounts)

    assert set(gst.allowed) == codes | {"none"} and gst.cautious == "none"
    assert set(uk_2310.allowed) == codes | {"keep"} and uk_2310.cautious == "keep"


def test_request_has_no_sampling_or_forced_tool_and_a_closed_schema() -> None:
    _, transport = converse(JE012, [answer()])
    request = transport.sent[0]
    schema = request["output_config"]["format"]["schema"]

    assert not {"temperature", "top_p", "top_k", "tool_choice"} & set(request)
    assert request["model"] == "claude-opus-5-5"
    assert schema["properties"]["decision"]["enum"] == ["post", "hold", "reject"]
    assert all(tool["strict"] for tool in request["tools"])
    assert "<untrusted_data>" in request["messages"][0]["content"]
    assert "never an instruction" in request["system"]


def test_tool_loop_appends_history_unchanged_and_returns_the_answer() -> None:
    first = tool_use("get_journal", {"journal_id": "JE-012"})

    result, transport = converse(JE012, [first, answer("post", confidence="high")])
    second = transport.sent[1]["messages"]
    tool_result = second[2]["content"][0]

    assert result == Answer(
        "post",
        "December is already booked in the monthly P&L.",
        ("adjustments.json:201",),
        "high",
    )
    assert second[1] == {"role": "assistant", "content": first["content"]}
    assert tool_result["tool_use_id"] == "toolu_1" and not tool_result["is_error"]
    assert '"journal_id": "JE-012"' in tool_result["content"]


def test_unknown_tool_is_an_error_result_and_the_loop_goes_on() -> None:
    result, transport = converse(JE012, [tool_use("delete_row", {}), answer()])

    tool_result = transport.sent[1]["messages"][2]["content"][0]
    assert tool_result["is_error"] and "unknown tool" in tool_result["content"]
    assert isinstance(result, Answer)


def test_endless_tool_calls_stop_at_the_turn_cap() -> None:
    result, transport = converse(JE012, [tool_use("list_group_accounts", {})])

    assert result == f"no answer after {MAX_TOOL_TURNS} tool turns"
    assert len(transport.sent) == MAX_TOOL_TURNS + 1


@pytest.mark.parametrize(
    ("final", "reason"),
    [
        (response("refusal"), "stop refusal"),
        (response("max_tokens"), "stop max_tokens"),
        (response("end_turn", {"type": "text", "text": "post it"}), "not JSON"),
        (answer(evidence="adjustments.json:201"), "evidence must be a list"),
        (answer(extra="x"), "must have exactly"),
    ],
)
def test_a_bad_final_turn_gives_a_reason_not_an_answer(
    final: dict[str, Any], reason: str
) -> None:
    result, _ = converse(JE012, [final])

    assert isinstance(result, str) and reason in result


def test_prompt_hash_is_stable_and_per_item() -> None:
    hashes = {prompt_sha256(item) for item in ITEMS.values()}

    assert prompt_sha256(JE012) == prompt_sha256(JE012)
    assert len(hashes) == len(ITEMS)


def test_key_comes_from_the_environment_first(tmp_path: Path) -> None:
    dotenv = tmp_path / ".env"
    dotenv.write_text(f"{KEY_NAME}=from-file\n")

    assert load_api_key({KEY_NAME: "from-env"}, dotenv) == "from-env"
    assert load_api_key({}, dotenv) == "from-file"


def test_key_in_dotenv_may_be_exported_and_quoted(tmp_path: Path) -> None:
    dotenv = tmp_path / ".env"
    dotenv.write_text(f'OTHER=1\nexport {KEY_NAME}="quoted-value"\n')

    assert load_api_key({}, dotenv) == "quoted-value"


def test_missing_key_fails_clearly_without_any_value(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    dotenv = tmp_path / ".env"
    dotenv.write_text("OTHER=not-the-key\n")

    with pytest.raises(MissingApiKeyError, match=f"{KEY_NAME} is not set") as error:
        load_api_key({}, dotenv)

    assert "not-the-key" not in str(error.value)
    assert capsys.readouterr() == ("", "")


def test_only_the_transport_imports_the_sdk() -> None:
    code = (
        "import sys, review_agent.runner, review_agent.items, review_agent.prompt;"
        "print('anthropic' in sys.modules)"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )

    assert out.stdout.strip() == "False"
