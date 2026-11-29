"""Command-line interface for auditable metadata comparisons."""

import argparse
import json
import sys

from .compare import MAX_DETAILS, compare
from .inputs import InputError, load_policy, load_snapshot


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version="cellmeta-receipt 0.1.0")
    subcommands = parser.add_subparsers(dest="command", required=True)
    check = subcommands.add_parser("check", help="compare two typed observation snapshots")
    check.add_argument("before")
    check.add_argument("after")
    check.add_argument("--policy", help="JSON policy declaring permitted transformations")
    check.add_argument("--counts-only", action="store_true", help="omit all row and column detail")
    check.add_argument("--max-details", type=int, default=100, help=f"keep at most this many details (0 to {MAX_DETAILS})")
    args = parser.parse_args(argv)
    try:
        before = load_snapshot(args.before)
        after = load_snapshot(args.after)
        result = compare(before, after, load_policy(args.policy), max_details=args.max_details, counts_only=args.counts_only)
    except (InputError, OSError) as error:
        print(f"cellmeta-receipt: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=True, allow_nan=False))
    return 0 if result["compatible"] else 1
