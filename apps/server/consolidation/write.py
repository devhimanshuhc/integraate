import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from consolidation.model import Issue
from consolidation.pipeline import RunResult

INITIALS = "hc"
CENT = Decimal("0.01")
OUTPUT_FILES = (
    "consolidated_tb.csv",
    "balance_sheet.json",
    "profit_and_loss.json",
    "changes_in_equity.json",
    "eliminations.csv",
    "issues.json",
    f"control_figures_{INITIALS}.json",
    "run_manifest.json",
)


def rounded(amount: Decimal) -> Decimal:
    """Policy 7: full precision until here, then 2 dp. A rounded zero is written as
    0.00, never -0.00, so reruns compare cleanly and readers see no stray sign."""
    result = amount.quantize(CENT, rounding=ROUND_HALF_UP)
    return result.copy_abs() if result.is_zero() else result


def clear_previous_outputs(output_dir: Path) -> None:
    for name in OUTPUT_FILES:
        (output_dir / name).unlink(missing_ok=True)


def issue_to_json(issue: Issue) -> dict[str, Any]:
    primary = issue.sources[0]
    return {
        "file": primary.file,
        "line": primary.line,
        "sources": [str(source) for source in issue.sources],
        "rule": issue.rule,
        "action": str(issue.action),
        "amount": None if issue.amount is None else str(rounded(issue.amount)),
        "currency": issue.currency,
        "affects": list(issue.affects),
        "detail": issue.detail,
    }


def write_json(path: Path, payload: Any) -> None:
    text = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False)
    path.write_text(text + "\n", encoding="utf-8")


def write_run_outputs(output_dir: Path, result: RunResult) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json(output_dir / "issues.json", [issue_to_json(i) for i in result.issues])
    write_json(output_dir / "run_manifest.json", result.run_manifest)
