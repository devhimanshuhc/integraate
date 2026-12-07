"""`pnpm review`: ask the review agent about each flagged item and record its answers.

It needs ANTHROPIC_API_KEY (environment or .env) and never prints it; the key is
checked first. It writes review/agent_decisions.json and review/agent_runs/, or the
file named by --out with agent_runs/ beside it. It refuses to overwrite an existing
decisions file without --replace, so approvals are never lost by accident.
"""

import argparse
import os
import sys
from collections.abc import Mapping
from pathlib import Path

from consolidation.load.agent_decisions import DEFAULT_AGENT_DECISIONS
from consolidation.load.overrides import DEFAULT_OVERRIDES
from consolidation.pack import DEFAULT_DATA_DIR
from review_agent.items import review_items
from review_agent.record import summary, write_record
from review_agent.review import review_item
from review_agent.runner import Settings
from review_agent.tools import load_context
from review_agent.transport import (
    DOTENV,
    AnthropicTransport,
    MissingApiKeyError,
    Transport,
    load_api_key,
)

EXIT_REFUSED = 2


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="review")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument(
        "--out",
        "--decisions",
        dest="decisions",
        type=Path,
        default=DEFAULT_AGENT_DECISIONS,
        help="where to write the decisions; transcripts go beside it in agent_runs/",
    )
    overrides = parser.add_mutually_exclusive_group()
    overrides.add_argument("--overrides", type=Path, default=DEFAULT_OVERRIDES)
    overrides.add_argument("--no-overrides", action="store_true")
    parser.add_argument("--model", default=Settings.model)
    parser.add_argument("--effort", default=Settings.effort)
    parser.add_argument(
        "--item",
        action="append",
        help="only items whose target names this key, e.g. JE-012 (repeatable)",
    )
    parser.add_argument("--replace", action="store_true")
    return parser.parse_args(argv)


def main(
    argv: list[str] | None = None,
    transport: Transport | None = None,
    environ: Mapping[str, str] = os.environ,
    dotenv: Path = DOTENV,
) -> int:
    args = parse_args(argv)
    if transport is None:
        try:
            transport = AnthropicTransport(load_api_key(environ, dotenv))
        except MissingApiKeyError as error:
            print(error, file=sys.stderr)
            return EXIT_REFUSED
    if args.decisions.is_file() and not args.replace:
        print(
            f"{args.decisions} exists; pass --replace to overwrite it "
            "(its approvals would be lost), or --out <file> to write elsewhere",
            file=sys.stderr,
        )
        return EXIT_REFUSED
    ctx = load_context(args.data, None if args.no_overrides else args.overrides)
    items = [
        item
        for item in review_items(ctx)
        if not args.item or set(args.item) & set(item.target.key)
    ]
    settings = Settings(args.model, args.effort)
    outcomes = [review_item(ctx, item, transport, settings) for item in items]
    write_record(outcomes, args.decisions, args.model, args.effort)
    print(summary(outcomes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
