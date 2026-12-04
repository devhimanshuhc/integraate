"""`pnpm consolidate` from the repo root runs this module."""

import argparse
import sys
from pathlib import Path

from consolidation.load.overrides import DEFAULT_OVERRIDES
from consolidation.model import InputFormatError
from consolidation.pack import DEFAULT_DATA_DIR, REPO_ROOT, DataPackError
from consolidation.pipeline import run
from consolidation.write import clear_previous_outputs, write_run_outputs

EXIT_CHECK_FAILED = 1
EXIT_HALTED = 2


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="consolidate")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "output")
    overrides = parser.add_mutually_exclusive_group()
    overrides.add_argument("--overrides", type=Path, default=DEFAULT_OVERRIDES)
    overrides.add_argument(
        "--no-overrides",
        action="store_true",
        help="ignore review/overrides.json and run on the data as given",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    clear_previous_outputs(args.output)
    try:
        result = run(args.data, None if args.no_overrides else args.overrides)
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
