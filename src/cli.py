#!/usr/bin/env python3
"""rent-flip: report GBFS stations where the headline total and the sum of
per-type counts disagree on "is there a vehicle to rent here?".

Usage:
    rent-flip --url <gbfs-discovery-url> [--json] [--timeout 12]
    rent-flip --file <station_status.json> [--json]
              [--vehicle-types-file <vehicle_types.json>]

Exit codes (frozen in SPEC_FREEZE.md):
    1  at least one strict flip found
    2  fetch / parse failure
    0  no strict flip

A flip is a SHOULD-level inconsistency in the feed, not proof a rider was
misled or that a vehicle was physically present or absent.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional, Sequence

try:  # run as a script / flat module (python src/cli.py)
    from core import classify_feed, parse_vehicle_type_ids, summarize
    from fetch import DEFAULT_TIMEOUT, FetchError, fetch_bundle
except ImportError:  # run as part of a package
    from .core import classify_feed, parse_vehicle_type_ids, summarize
    from .fetch import DEFAULT_TIMEOUT, FetchError, fetch_bundle


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rent-flip",
        description=(
            "Report stations where the GBFS headline total "
            "(num_bikes_available / num_vehicles_available) and the sum of "
            "vehicle_types_available counts give opposite answers to "
            "'is there a vehicle to rent here?'."
        ),
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--url", metavar="URL",
        help="GBFS auto-discovery (gbfs.json) URL",
    )
    source.add_argument(
        "--file", metavar="PATH",
        help="local station_status JSON file",
    )
    parser.add_argument(
        "--vehicle-types-file", metavar="PATH",
        help="local vehicle_types JSON file (with --file; enables the "
             "unresolved vehicle_type_id exclusion)",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="emit the report as JSON",
    )
    parser.add_argument(
        "--timeout", type=float, default=DEFAULT_TIMEOUT, metavar="SECONDS",
        help=f"per-request timeout for --url (default {DEFAULT_TIMEOUT:g})",
    )
    parser.add_argument(
        "--include-absent-flags", action="store_true",
        help="sensitivity mode: treat absent is_installed/is_renting as "
             "true (strict mode, the default, treats absent as ineligible)",
    )
    return parser


def _load_json_file(path: str) -> object:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise FetchError(f"cannot read {path}: {exc}") from exc
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise FetchError(f"invalid JSON in {path}: {exc}") from exc


def run(args: argparse.Namespace) -> dict:
    """Execute one check and return the report dict.  Raises FetchError /
    ValueError on fetch or parse failure."""
    enrichment_errors: dict = {}
    if args.url:
        bundle = fetch_bundle(args.url, timeout=args.timeout)
        payload = bundle.station_status
        source = args.url
        enrichment_errors = bundle.enrichment_errors
        known_ids = None
        if bundle.vehicle_types is not None:
            try:
                known_ids = parse_vehicle_type_ids(bundle.vehicle_types)
            except ValueError as exc:
                enrichment_errors["vehicle_types"] = str(exc)
    else:
        payload = _load_json_file(args.file)
        source = args.file
        known_ids = None
        if args.vehicle_types_file:
            known_ids = parse_vehicle_type_ids(
                _load_json_file(args.vehicle_types_file)
            )

    feed, results = classify_feed(
        payload,
        known_vehicle_type_ids=known_ids,
        include_absent_flags=args.include_absent_flags,
    )
    counts = summarize(results)
    flips = [
        r.to_dict() for r in results if r.strict_eligible and r.is_flip
    ]
    arith = [
        r.to_dict()
        for r in results
        if r.strict_eligible and r.is_arith_diff and not r.is_flip
    ]
    return {
        "source": source,
        "version": feed.version,
        "last_updated": feed.last_updated,
        "strict": not args.include_absent_flags,
        "unresolved_check": known_ids is not None,
        "enrichment_errors": enrichment_errors,
        "counts": counts,
        "flips": flips,
        "arith_diff_no_flip": arith,
    }


def _print_text(report: dict) -> None:
    counts = report["counts"]
    print(f"source: {report['source']}")
    print(
        f"stations: {counts['stations']}  "
        f"strict-eligible: {counts['strict_eligible']}  "
        f"flips: {counts['flips']}  "
        f"arith-diff-no-flip: {counts['arith_diff_no_flip']}  "
        f"excluded stale/unresolved: "
        f"{counts['excluded_stale']}/{counts['excluded_unresolved']}"
    )
    for flip in report["flips"]:
        print(
            f"FLIP {flip['station_id']}: {flip['total_field']}="
            f"{flip['total']} type_sum={flip['type_sum']} "
            f"({flip['direction']})"
        )
    if not report["flips"]:
        print("no flips")


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        report = run(args)
    except (FetchError, ValueError) as exc:
        if args.json:
            print(json.dumps({"error": str(exc)}), file=sys.stderr)
        else:
            print(f"rent-flip: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _print_text(report)
    return 1 if report["counts"]["flips"] >= 1 else 0


if __name__ == "__main__":
    sys.exit(main())
