"""`pnpm consolidate` from the repo root runs this module."""

import argparse
import sys
from pathlib import Path

from consolidation.load.overrides import DEFAULT_OVERRIDES
from consolidation.model import InputFormatError
from consolidation.pack import DEFAULT_DATA_DIR, REPO_ROOT, DataPackError
from consolidation.pipeline import run
from consolidation.write import clear_previous_outputs, write_run_outputs

EXIT_HALTED = 2


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="consolidate")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "output")
    parser.add_argument("--overrides", type=Path, default=DEFAULT_OVERRIDES)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    clear_previous_outputs(args.output)
    try:
        result = run(args.data, args.overrides)
    except (DataPackError, InputFormatError) as error:
        print(f"HALT: {error}", file=sys.stderr)
        return EXIT_HALTED
    write_run_outputs(args.output, result)
    print(f"wrote {args.output}: {len(result.issues)} issue(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
