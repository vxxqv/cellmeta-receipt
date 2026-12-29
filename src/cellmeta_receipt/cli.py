"""Command-line interface for auditable metadata comparisons."""

import argparse
import json
import sys

from .align import align_snapshot
from .replay import verify_receipt
from .axis import compare_axis
from .compare import MAX_DETAILS, compare
from .inputs import InputError, load_observation_axis, load_policy, load_snapshot


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version="cellmeta-receipt 0.4.1")
    subcommands = parser.add_subparsers(dest="command", required=True)
    check = argparse.ArgumentParser(add_help=False)
    check.add_argument("before")
    check.add_argument("after")
    check.add_argument("--policy", help="JSON policy declaring permitted transformations")
    check.add_argument("--counts-only", action="store_true", help="omit all row and column detail")
    check.add_argument("--max-details", type=int, default=100, help=f"keep at most this many details (0 to {MAX_DETAILS})")
    axis = argparse.ArgumentParser(add_help=False)
    axis.add_argument("metadata", help="typed metadata snapshot JSON")
    axis.add_argument("observations", help="ordered UTF-8 sidecar with one observation ID per line")
    axis.add_argument("--binding", choices=("keyed", "positional"), required=True)
    axis.add_argument("--expected-observations", help="exact selected roster for keyed binding")
    axis.add_argument("--counts-only", action="store_true", help="omit all observation details")
    axis.add_argument("--max-details", type=int, default=100, help=f"keep at most this many details (0 to {MAX_DETAILS})")
    for common, suffix, help_text in (
        (check, "", "compare two typed observation snapshots"),
        (axis, "-axis", "check that exported observations bind to a metadata snapshot"),
    ):
        subcommands.add_parser("check" + suffix, help=help_text, parents=[common])
        verify = subcommands.add_parser("verify" + suffix, help="replay and compare a saved receipt",
                                        parents=[common])
        verify.add_argument("--receipt", required=True, help="saved JSON from check" + suffix)
    align = subcommands.add_parser("align-axis", help="write a new metadata snapshot in exact observation order")
    align.add_argument("metadata", help="typed metadata snapshot JSON")
    align.add_argument("observations", help="ordered UTF-8 sidecar with one observation ID per line")
    align.add_argument("--output", required=True, help="new aligned metadata JSON file")
    args = parser.parse_args(argv)
    try:
        if args.command == "align-axis":
            missing, extra = align_snapshot(load_snapshot(args.metadata), load_observation_axis(args.observations), args.output)
            if missing or extra:
                print(f"cellmeta-receipt: different observation IDs ({missing} axis IDs missing from metadata, "
                      f"{extra} metadata IDs outside axis)", file=sys.stderr)
                return 1
            return 0
        if args.command in ("check-axis", "verify-axis"):
            metadata = load_snapshot(args.metadata)
            observations = load_observation_axis(args.observations)
            roster = load_observation_axis(args.expected_observations) if args.expected_observations is not None else None
            result = compare_axis(metadata, observations, args.binding, roster,
                                  max_details=args.max_details, counts_only=args.counts_only)
        else:
            before = load_snapshot(args.before)
            after = load_snapshot(args.after)
            result = compare(before, after, load_policy(args.policy), max_details=args.max_details, counts_only=args.counts_only)
        if args.command in ("verify", "verify-axis"):
            verification = verify_receipt(args.receipt, result)
            print(json.dumps(verification, indent=2, sort_keys=True))
            return 0 if verification["verified"] else 1
    except (InputError, OSError) as error:
        message = error
        if args.command in ("verify", "verify-axis"):
            message = "invalid replay input or options"
        elif getattr(args, "counts_only", False):
            message = "invalid axis input or options" if args.command == "check-axis" else "invalid comparison input or options"
        print(f"cellmeta-receipt: {message}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=True, allow_nan=False))
    return 0 if result["compatible"] else 1
