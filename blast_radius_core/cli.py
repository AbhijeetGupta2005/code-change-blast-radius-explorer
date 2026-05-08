from __future__ import annotations

import argparse
import json
from pathlib import Path

from blast_radius_report import write_html_report

from .runner import analyze_codebase


def print_human_summary(
    result: dict[str, object],
    missing: list[str],
    hubs: list[str],
    reverse_graph: dict[str, set[str]],
    show_paths: bool,
    top_hubs: int,
    top_cycles: int,
) -> None:
    print("Code Change Blast-Radius Explorer")
    print("=" * 34)
    print(f"Changed files: {', '.join(result['changed_files'])}")
    print()

    if missing:
        print("Files not found in scanned graph:")
        for item in missing:
            print(f"  - {item}")
        print()

    print("Impacted files by distance:")
    for item in result["impacted"]:
        test_tag = " [test]" if item["is_test"] else ""
        cycle_tag = f" [cycle:{item['cycle_size']}]" if item["in_cycle"] else ""
        print(
            "  - "
            f"d={item['distance']} "
            f"score={item['risk_score']:>2} "
            f"dependents={item['dependent_count']} "
            f"deps={item['dependency_count']} "
            f"{item['file']}{test_tag}{cycle_tag}"
        )
        if show_paths:
            print(f"    path: {' -> '.join(item['path_from_change'])}")

    print()
    print("Impacted areas:")
    impacted_areas = result["impacted_areas"]
    if impacted_areas:
        for area in impacted_areas:
            changed_fragment = ""
            if area["changed_count"]:
                changed_fragment = f", changed={area['changed_count']}"
            print(
                "  - "
                f"{area['area']}: files={area['file_count']}, "
                f"tests={area['test_count']}, "
                f"closest_d={area['closest_distance']}, "
                f"peak_score={area['highest_risk_score']}{changed_fragment}"
            )
    else:
        print("  - none detected")

    print()
    print("Likely tests to rerun:")
    prioritized_tests = result["prioritized_tests"]
    if prioritized_tests:
        for test in prioritized_tests:
            print(
                "  - "
                f"score={test['priority_score']:>2} "
                f"d={test['distance']} "
                f"{test['file']} "
                f"(from {test['source_change']})"
            )
    else:
        print("  - none detected")

    print()
    print("Top dependency hubs:")
    printed_hub = False
    for file in hubs[:top_hubs]:
        dependent_count = len(reverse_graph.get(file, set()))
        if dependent_count:
            printed_hub = True
            print(f"  - {file} ({dependent_count} dependents)")
    if not printed_hub:
        print("  - none detected")

    print()
    print("Strongly coupled clusters:")
    clusters = result["coupled_components"][:top_cycles]
    if clusters:
        for cluster in clusters:
            print(f"  - {', '.join(cluster)}")
    else:
        print("  - none detected")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Estimate a code change blast radius.")
    parser.add_argument("--root", required=True, help="Root folder of the codebase to scan.")
    parser.add_argument(
        "--changed",
        nargs="+",
        required=True,
        help="Changed files relative to the root folder.",
    )
    parser.add_argument("--json", action="store_true", help="Print JSON output.")
    parser.add_argument(
        "--show-paths",
        action="store_true",
        help="Show one shortest propagation path for each impacted file.",
    )
    parser.add_argument(
        "--max-distance",
        type=int,
        default=None,
        help="Limit how far impact propagation can spread.",
    )
    parser.add_argument(
        "--top-hubs",
        type=int,
        default=5,
        help="How many dependency hubs to show in the human summary.",
    )
    parser.add_argument(
        "--top-cycles",
        type=int,
        default=3,
        help="How many strongly coupled clusters to show in the human summary.",
    )
    parser.add_argument(
        "--html-report",
        nargs="?",
        const="blast_radius_report.html",
        help="Write a self-contained HTML report. Optionally provide an output path.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    try:
        analysis = analyze_codebase(args.root, args.changed, max_distance=args.max_distance)
    except ValueError as exc:
        raise SystemExit(str(exc))

    result = analysis["result"]
    missing = analysis["missing_files"]
    hubs = analysis["hubs"]
    reverse_graph = analysis["reverse_graph"]

    html_report_path: str | None = None
    if args.html_report:
        html_report_path = write_html_report(
            Path(args.html_report), result, missing
        ).as_posix()

    if args.json:
        payload = {"result": result, "missing_files": missing}
        if html_report_path:
            payload["html_report"] = html_report_path
        print(json.dumps(payload, indent=2))
        return

    print_human_summary(
        result,
        missing,
        hubs,
        reverse_graph,
        show_paths=args.show_paths,
        top_hubs=args.top_hubs,
        top_cycles=args.top_cycles,
    )
    print()
    print(
        f"Scanned {result['graph_stats']['files_scanned']} files, "
        f"{result['graph_stats']['edges']} dependency edges, "
        f"{result['graph_stats']['impacted_edges']} impact edges, and "
        f"{result['graph_stats']['strongly_coupled_clusters']} strongly coupled clusters."
    )
    if html_report_path:
        print(f"HTML report written to {html_report_path}")
