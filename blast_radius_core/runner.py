from __future__ import annotations

from pathlib import Path

from .analysis import bfs_blast_radius, summarize_results
from .project import get_project_data


def normalize_changed_paths(root: Path, changed_values: list[str]) -> list[str]:
    normalized: list[str] = []
    root_resolved = root.resolve()

    for raw_value in changed_values:
        candidate = Path(raw_value)
        if candidate.is_absolute():
            try:
                normalized.append(candidate.resolve().relative_to(root_resolved).as_posix())
                continue
            except ValueError:
                pass
        normalized.append(candidate.as_posix())

    return normalized


def analyze_codebase(
    root: Path | str,
    changed_values: list[str],
    max_distance: int | None = None,
) -> dict[str, object]:
    root_path = Path(root).resolve()

    if not root_path.is_dir():
        raise ValueError(f"Root folder not found: {root_path}")
    if max_distance is not None:
        if not isinstance(max_distance, int):
            raise ValueError("--max-distance must be a whole number.")
        if max_distance < 0:
            raise ValueError("--max-distance must be 0 or greater.")

    project_data = get_project_data(root_path)
    graph = project_data.graph
    reverse_graph = project_data.reverse_graph

    normalized_changed = normalize_changed_paths(root_path, changed_values)
    distances, parents, missing = bfs_blast_radius(
        normalized_changed,
        reverse_graph,
        max_distance=max_distance,
    )
    result = summarize_results(
        graph,
        reverse_graph,
        normalized_changed,
        distances,
        parents,
        project_data.component_lookup,
    )
    result["root"] = root_path.as_posix()
    result["graph_stats"] = {
        "files_scanned": len(project_data.files),
        "edges": sum(len(neighbors) for neighbors in graph.values()),
        "strongly_coupled_clusters": len(result["coupled_components"]),
        "largest_cluster": max(
            (len(component) for component in result["coupled_components"]),
            default=0,
        ),
        "impacted_edges": len(result["impact_graph"]["edges"]),
    }

    return {
        "root_path": root_path,
        "graph": graph,
        "reverse_graph": reverse_graph,
        "hubs": project_data.hubs,
        "missing_files": missing,
        "result": result,
    }
