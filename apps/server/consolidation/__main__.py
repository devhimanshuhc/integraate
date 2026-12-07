"""`pnpm consolidate` from the repo root runs this module."""

import argparse
import os
import sys
from pathlib import Path

from consolidation.load.agent_decisions import DEFAULT_AGENT_DECISIONS
from consolidation.load.overrides import DEFAULT_OVERRIDES
from consolidation.model import InputFormatError
from consolidation.pack import DEFAULT_DATA_DIR, REPO_ROOT, DataPackError
from consolidation.pipeline import run
from consolidation.write import clear_previous_outputs, write_run_outputs

EXIT_CHECK_FAILED = 1
EXIT_HALTED = 2


def caller_path(value: str) -> Path:
    """`uv run --directory apps/server` moves the working directory, so a relative
    path is read from the folder the command was typed in: INIT_CWD under pnpm,
    else the shell's PWD."""
    path = Path(value)
    if path.is_absolute():
        return path
    caller = os.environ.get("INIT_CWD") or os.environ.get("PWD") or Path.cwd()
    return Path(caller) / path


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="consolidate")
    parser.add_argument("--data", type=caller_path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--output", type=caller_path, default=REPO_ROOT / "output")
    overrides = parser.add_mutually_exclusive_group()
    overrides.add_argument("--overrides", type=caller_path, default=DEFAULT_OVERRIDES)
    overrides.add_argument(
        "--no-overrides",
        action="store_true",
        help="ignore review/overrides.json and run on the data as given",
    )
    agent = parser.add_mutually_exclusive_group()
    agent.add_argument("--agent-decisions", type=caller_path)
    agent.add_argument(
        "--no-agent",
        action="store_true",
        help="ignore review/agent_decisions.json; the output then has no agent input",
    )
    return parser.parse_args(argv)


def agent_decisions_path(args: argparse.Namespace) -> Path | None:
    """The default file is optional; a file named with --agent-decisions is not."""
    if args.no_agent:
        return None
    if args.agent_decisions is not None:
        return Path(args.agent_decisions)
    return DEFAULT_AGENT_DECISIONS if DEFAULT_AGENT_DECISIONS.is_file() else None


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    clear_previous_outputs(args.output)
    try:
        result = run(
            args.data,
            None if args.no_overrides else args.overrides,
            agent_decisions_path(args),
        )
    except (DataPackError, InputFormatError) as error:
        print(f"HALT: {error}", file=sys.stderr)
        return EXIT_HALTED
    write_run_outputs(args.output, result)
    print(f"wrote {args.output}: {len(result.issues)} issue(s)")
    if not result.checks_passed:
        print("CHECK FAILED: see issues.json (check.failed)", file=sys.stderr)
        return EXIT_CHECK_FAILED
    return 0


if __name__ == "__main__":
    sys.exit(main())
