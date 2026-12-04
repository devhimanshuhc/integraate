"""The only module that writes files. A failed check writes issues and manifest only."""

from pathlib import Path
from typing import Any

from consolidation.model import Issue
from consolidation.pipeline import RunResult
from consolidation.write_controls import control_figures
from consolidation.write_format import json_text, rounded
from consolidation.write_statements import (
    balance_sheet,
    changes_in_equity,
    profit_and_loss,
)
from consolidation.write_tables import consolidated_tb_csv, eliminations_csv

INITIALS = "hc"
CONTROL_FIGURES_FILE = f"control_figures_{INITIALS}.json"
OUTPUT_FILES = (
    "consolidated_tb.csv",
    "balance_sheet.json",
    "profit_and_loss.json",
    "changes_in_equity.json",
    "eliminations.csv",
    "issues.json",
    CONTROL_FIGURES_FILE,
    "run_manifest.json",
)

__all__ = ["OUTPUT_FILES", "clear_previous_outputs", "rounded", "write_run_outputs"]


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


def results(result: RunResult) -> dict[str, str]:
    tb, statements = result.group_tb, result.statements
    return {
        "consolidated_tb.csv": consolidated_tb_csv(tb),
        "eliminations.csv": eliminations_csv(tb.entries),
        "balance_sheet.json": json_text(balance_sheet(tb, statements)),
        "profit_and_loss.json": json_text(profit_and_loss(tb, statements)),
        "changes_in_equity.json": json_text(changes_in_equity(statements)),
        CONTROL_FIGURES_FILE: json_text(control_figures(result)),
    }


def write_run_outputs(output_dir: Path, result: RunResult) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    files = {
        "issues.json": json_text([issue_to_json(i) for i in result.issues]),
        "run_manifest.json": json_text(result.run_manifest),
        **(results(result) if result.checks_passed else {}),
    }
    for name, text in files.items():
        (output_dir / name).write_text(text, encoding="utf-8")
