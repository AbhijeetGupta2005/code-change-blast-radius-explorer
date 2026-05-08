from __future__ import annotations

from collections import deque

from .utils import infer_area, is_test_file


def bfs_blast_radius(
    changed_files: list[str],
    reverse_graph: dict[str, set[str]],
    max_distance: int | None = None,
) -> tuple[dict[str, int], dict[str, str | None], list[str]]:
    distances: dict[str, int] = {}
    parents: dict[str, str | None] = {}
    missing: list[str] = []
    queue: deque[str] = deque()

    for changed in changed_files:
        if changed not in reverse_graph:
            missing.append(changed)
            continue
        if changed in distances:
            continue
        distances[changed] = 0
        parents[changed] = None
        queue.append(changed)

    while queue:
        node = queue.popleft()
        distance = distances[node]
        if max_distance is not None and distance >= max_distance:
            continue

        for dependent in sorted(reverse_graph.get(node, set())):
            next_distance = distance + 1
            if dependent not in distances or next_distance < distances[dependent]:
                distances[dependent] = next_distance
                parents[dependent] = node
                queue.append(dependent)

    return distances, parents, missing


def find_strongly_connected_components(graph: dict[str, set[str]]) -> list[list[str]]:
    index = 0
    stack: list[str] = []
    indices: dict[str, int] = {}
    lowlinks: dict[str, int] = {}
    on_stack: set[str] = set()
    components: list[list[str]] = []

    def strongconnect(node: str) -> None:
        nonlocal index
        indices[node] = index
        lowlinks[node] = index
        index += 1
        stack.append(node)
        on_stack.add(node)

        for neighbor in graph.get(node, set()):
            if neighbor not in indices:
                strongconnect(neighbor)
                lowlinks[node] = min(lowlinks[node], lowlinks[neighbor])
            elif neighbor in on_stack:
                lowlinks[node] = min(lowlinks[node], indices[neighbor])

        if lowlinks[node] == indices[node]:
            component: list[str] = []
            while True:
                member = stack.pop()
                on_stack.remove(member)
                component.append(member)
                if member == node:
                    break
            component.sort()
            if len(component) > 1:
                components.append(component)

    for node in sorted(graph):
        if node not in indices:
            strongconnect(node)

    components.sort(key=lambda item: (-len(item), item))
    return components


def build_component_lookup(
    graph: dict[str, set[str]], components: list[list[str]]
) -> dict[str, list[str]]:
    lookup: dict[str, list[str]] = {}
    for component in components:
        for member in component:
            lookup[member] = component

    for node in graph:
        if node not in lookup and node in graph.get(node, set()):
            lookup[node] = [node]
    return lookup


def reconstruct_path(target: str, parents: dict[str, str | None]) -> list[str]:
    path: list[str] = []
    current: str | None = target
    while current is not None:
        path.append(current)
        current = parents.get(current)
    path.reverse()
    return path


def rank_hubs(reverse_graph: dict[str, set[str]]) -> list[str]:
    return sorted(reverse_graph, key=lambda item: (-len(reverse_graph[item]), item))


def summarize_impacted_areas(impacted: list[dict[str, object]]) -> list[dict[str, object]]:
    buckets: dict[str, dict[str, object]] = {}

    for item in impacted:
        area = infer_area(str(item["file"]))
        bucket = buckets.setdefault(
            area,
            {
                "area": area,
                "file_count": 0,
                "test_count": 0,
                "changed_count": 0,
                "closest_distance": item["distance"],
                "highest_risk_score": item["risk_score"],
            },
        )
        bucket["file_count"] = int(bucket["file_count"]) + 1
        bucket["test_count"] = int(bucket["test_count"]) + int(bool(item["is_test"]))
        bucket["changed_count"] = int(bucket["changed_count"]) + int(item["distance"] == 0)
        bucket["closest_distance"] = min(
            int(bucket["closest_distance"]), int(item["distance"])
        )
        bucket["highest_risk_score"] = max(
            int(bucket["highest_risk_score"]), int(item["risk_score"])
        )

    areas = list(buckets.values())
    areas.sort(
        key=lambda item: (
            int(item["closest_distance"]),
            -int(item["file_count"]),
            str(item["area"]),
        )
    )
    return areas


def build_impact_graph(
    impacted: list[dict[str, object]], reverse_graph: dict[str, set[str]]
) -> dict[str, list[dict[str, object]]]:
    impacted_files = {str(item["file"]) for item in impacted}
    nodes: list[dict[str, object]] = []

    for item in impacted:
        if int(item["distance"]) == 0:
            kind = "changed"
        elif bool(item["is_test"]):
            kind = "test"
        elif bool(item["in_cycle"]):
            kind = "cycle"
        else:
            kind = "impacted"

        nodes.append(
            {
                "file": item["file"],
                "distance": item["distance"],
                "risk_score": item["risk_score"],
                "dependent_count": item["dependent_count"],
                "dependency_count": item["dependency_count"],
                "is_test": item["is_test"],
                "in_cycle": item["in_cycle"],
                "cycle_size": item["cycle_size"],
                "area": infer_area(str(item["file"])),
                "path_from_change": item["path_from_change"],
                "source_change": item["source_change"],
                "kind": kind,
            }
        )

    nodes.sort(
        key=lambda item: (
            int(item["distance"]),
            -int(item["risk_score"]),
            str(item["file"]),
        )
    )

    edges: list[dict[str, object]] = []
    for source in sorted(impacted_files):
        for target in sorted(reverse_graph.get(source, set()) & impacted_files):
            edges.append(
                {
                    "source": source,
                    "target": target,
                }
            )

    return {"nodes": nodes, "edges": edges}


def build_area_impact_graph(
    impact_graph: dict[str, list[dict[str, object]]]
) -> dict[str, list[dict[str, object]]]:
    area_nodes: dict[str, dict[str, object]] = {}
    file_to_area: dict[str, str] = {}
    edge_weights: dict[tuple[str, str], int] = {}

    for node in impact_graph["nodes"]:
        area = str(node["area"])
        file_to_area[str(node["file"])] = area
        entry = area_nodes.get(area)
        if entry is None:
            entry = {
                "id": area,
                "area": area,
                "label": area,
                "distance": int(node["distance"]),
                "risk_score": int(node["risk_score"]),
                "file_count": 0,
                "test_count": 0,
                "changed_count": 0,
                "cycle_count": 0,
                "dependent_count": 0,
                "dependency_count": 0,
                "representative_path": list(node["path_from_change"]),
                "source_changes": [],
                "kind": "impacted",
            }
            area_nodes[area] = entry

        entry["file_count"] = int(entry["file_count"]) + 1
        entry["test_count"] = int(entry["test_count"]) + int(bool(node["is_test"]))
        entry["changed_count"] = int(entry["changed_count"]) + int(int(node["distance"]) == 0)
        entry["cycle_count"] = int(entry["cycle_count"]) + int(bool(node["in_cycle"]))
        entry["dependent_count"] = int(entry["dependent_count"]) + int(node["dependent_count"])
        entry["dependency_count"] = int(entry["dependency_count"]) + int(node["dependency_count"])
        entry["distance"] = min(int(entry["distance"]), int(node["distance"]))
        if int(node["risk_score"]) > int(entry["risk_score"]):
            entry["risk_score"] = int(node["risk_score"])
        if (
            int(node["distance"]) < len(entry["representative_path"]) - 1
            or (
                int(node["distance"]) == len(entry["representative_path"]) - 1
                and int(node["risk_score"]) >= int(entry["risk_score"])
            )
        ):
            entry["representative_path"] = list(node["path_from_change"])

        source_change = str(node["source_change"])
        if source_change not in entry["source_changes"]:
            entry["source_changes"].append(source_change)

    for entry in area_nodes.values():
        if int(entry["changed_count"]) > 0:
            entry["kind"] = "changed"
        elif int(entry["test_count"]) == int(entry["file_count"]) and int(entry["file_count"]) > 0:
            entry["kind"] = "test"
        elif int(entry["cycle_count"]) > 0:
            entry["kind"] = "cycle"

        entry["source_changes"].sort()

    for edge in impact_graph["edges"]:
        source_area = file_to_area.get(str(edge["source"]))
        target_area = file_to_area.get(str(edge["target"]))
        if source_area is None or target_area is None:
            continue
        if source_area == target_area:
            continue
        edge_key = (source_area, target_area)
        edge_weights[edge_key] = edge_weights.get(edge_key, 0) + 1

    nodes = sorted(
        area_nodes.values(),
        key=lambda item: (
            int(item["distance"]),
            -int(item["risk_score"]),
            str(item["area"]),
        ),
    )
    edges = [
        {"source": source, "target": target, "weight": weight}
        for (source, target), weight in sorted(edge_weights.items())
    ]
    return {"nodes": nodes, "edges": edges}


def build_prioritized_tests(
    impacted: list[dict[str, object]],
    changed_files: list[str],
) -> list[dict[str, object]]:
    impacted_lookup = {str(item["file"]): item for item in impacted}
    prioritized: list[dict[str, object]] = []

    for item in impacted:
        if not bool(item["is_test"]):
            continue

        path_from_change = list(item["path_from_change"])
        source_file = str(item["source_change"])
        source_item = impacted_lookup.get(source_file)
        source_risk = int(source_item["risk_score"]) if source_item else 0
        distance = int(item["distance"])
        direct_bonus = 10 if distance == 1 else 0
        distance_bonus = max(0, 18 - (distance * 4))
        upstream_bonus = min(source_risk, 20)
        cycle_bonus = 4 if source_item and bool(source_item["in_cycle"]) else 0
        score = 50 + distance_bonus + direct_bonus + upstream_bonus + cycle_bonus

        reasons = []
        if distance == 1:
            reasons.append("direct dependency of the changed file")
        else:
            reasons.append(f"reachable in {distance} hops")
        if source_item:
            reasons.append(
                f"upstream file {source_file} has risk score {source_risk}"
            )
        if len(path_from_change) > 1:
            reasons.append(f"path: {' -> '.join(path_from_change[:-1])}")

        prioritized.append(
            {
                "file": str(item["file"]),
                "priority_score": score,
                "distance": distance,
                "source_change": source_file,
                "risk_score": int(item["risk_score"]),
                "source_risk_score": source_risk,
                "path_from_change": path_from_change,
                "reasons": reasons,
            }
        )

    prioritized.sort(
        key=lambda item: (
            -int(item["priority_score"]),
            int(item["distance"]),
            str(item["file"]),
        )
    )
    return prioritized


def summarize_results(
    graph: dict[str, set[str]],
    reverse_graph: dict[str, set[str]],
    changed_files: list[str],
    distances: dict[str, int],
    parents: dict[str, str | None],
    component_lookup: dict[str, list[str]],
) -> dict[str, object]:
    impacted: list[dict[str, object]] = []
    for file, distance in distances.items():
        dependent_count = len(reverse_graph.get(file, set()))
        dependency_count = len(graph.get(file, set()))
        cycle_members = component_lookup.get(file, [])
        cycle_size = len(cycle_members)
        path_from_change = reconstruct_path(file, parents)
        risk_score = (
            max(1, 12 - (distance * 2))
            + (dependent_count * 2)
            + min(dependency_count, 3)
            + (3 if cycle_size > 1 else 0)
        )

        impacted.append(
            {
                "file": file,
                "distance": distance,
                "risk_score": risk_score,
                "dependent_count": dependent_count,
                "dependency_count": dependency_count,
                "is_test": is_test_file(file),
                "in_cycle": cycle_size > 1,
                "cycle_size": cycle_size,
                "path_from_change": path_from_change,
                "source_change": path_from_change[0],
            }
        )

    impacted.sort(
        key=lambda item: (
            int(item["distance"]),
            -int(item["risk_score"]),
            str(item["file"]),
        )
    )

    direct = [str(item["file"]) for item in impacted if int(item["distance"]) == 1]
    transitive = [str(item["file"]) for item in impacted if int(item["distance"]) >= 2]
    coupled_components = sorted(
        {tuple(component) for component in component_lookup.values()},
        key=lambda component: (-len(component), component),
    )
    prioritized_tests = build_prioritized_tests(impacted, changed_files)
    likely_tests = [str(item["file"]) for item in prioritized_tests]
    impacted_areas = summarize_impacted_areas(impacted)
    impact_graph = build_impact_graph(impacted, reverse_graph)
    area_impact_graph = build_area_impact_graph(impact_graph)

    return {
        "changed_files": changed_files,
        "directly_impacted": direct,
        "transitively_impacted": transitive,
        "likely_tests": likely_tests,
        "prioritized_tests": prioritized_tests,
        "impacted": impacted,
        "impacted_areas": impacted_areas,
        "impact_graph": impact_graph,
        "area_impact_graph": area_impact_graph,
        "coupled_components": [list(component) for component in coupled_components],
    }
