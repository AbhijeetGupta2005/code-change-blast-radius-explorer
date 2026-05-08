from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

from .analysis import (
    build_component_lookup,
    find_strongly_connected_components,
    rank_hubs,
)
from .js_ts_parser import extract_js_import_targets, resolve_js_import
from .python_parser import build_python_module_map, extract_python_dependencies
from .scan import scan_files_with_snapshot
from .utils import MAX_DEPENDENCY_CACHE_ENTRIES, MAX_PROJECT_CACHE_ENTRIES


@dataclass
class ProjectData:
    root_path: Path
    files: dict[str, Path]
    file_snapshot: tuple[tuple[str, int, int], ...]
    module_map: dict[str, str]
    graph: dict[str, set[str]]
    reverse_graph: dict[str, set[str]]
    components: list[list[str]]
    component_lookup: dict[str, list[str]]
    hubs: list[str]


@dataclass
class DependencyCacheEntry:
    mtime_ns: int
    size: int
    resolver_signature: tuple[str, ...]
    dependencies: set[str]


_PROJECT_CACHE: OrderedDict[str, ProjectData] = OrderedDict()
_DEPENDENCY_CACHE: OrderedDict[str, DependencyCacheEntry] = OrderedDict()


def extract_dependencies(
    relative: str, path: Path, files: dict[str, Path], module_map: dict[str, str]
) -> set[str]:
    text = path.read_text(encoding="utf-8", errors="ignore")

    if path.suffix == ".py":
        return extract_python_dependencies(relative, text, module_map)

    dependencies: set[str] = set()
    for import_target in extract_js_import_targets(text):
        resolved = resolve_js_import(relative, import_target, files)
        if resolved:
            dependencies.add(resolved)
    return dependencies


def get_cached_dependencies(
    relative: str,
    path: Path,
    files: dict[str, Path],
    module_map: dict[str, str],
    resolver_signature: tuple[str, ...],
) -> set[str]:
    stat_result = path.stat()
    cache_key = path.resolve().as_posix()
    cached = _DEPENDENCY_CACHE.get(cache_key)

    if (
        cached
        and cached.mtime_ns == stat_result.st_mtime_ns
        and cached.size == stat_result.st_size
        and cached.resolver_signature == resolver_signature
    ):
        _DEPENDENCY_CACHE.move_to_end(cache_key)
        return set(cached.dependencies)

    dependencies = extract_dependencies(relative, path, files, module_map)
    _DEPENDENCY_CACHE[cache_key] = DependencyCacheEntry(
        mtime_ns=stat_result.st_mtime_ns,
        size=stat_result.st_size,
        resolver_signature=resolver_signature,
        dependencies=set(dependencies),
    )

    while len(_DEPENDENCY_CACHE) > MAX_DEPENDENCY_CACHE_ENTRIES:
        _DEPENDENCY_CACHE.popitem(last=False)

    return dependencies


def build_graph_from_files(
    files: dict[str, Path], module_map: dict[str, str]
) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    graph: dict[str, set[str]] = {relative: set() for relative in files}
    reverse_graph: dict[str, set[str]] = {relative: set() for relative in files}
    resolver_signature = tuple(sorted(files))

    for relative, path in files.items():
        dependencies = get_cached_dependencies(
            relative,
            path,
            files,
            module_map,
            resolver_signature,
        )
        graph[relative] = dependencies
        for dependency in dependencies:
            reverse_graph[dependency].add(relative)

    return graph, reverse_graph


def clear_project_cache() -> None:
    _PROJECT_CACHE.clear()
    _DEPENDENCY_CACHE.clear()


def dependency_cache_stats() -> dict[str, int]:
    return {"entries": len(_DEPENDENCY_CACHE)}


def store_project_cache(project_data: ProjectData) -> None:
    cache_key = project_data.root_path.as_posix()
    if cache_key in _PROJECT_CACHE:
        _PROJECT_CACHE.pop(cache_key)
    _PROJECT_CACHE[cache_key] = project_data

    while len(_PROJECT_CACHE) > MAX_PROJECT_CACHE_ENTRIES:
        _PROJECT_CACHE.popitem(last=False)


def get_project_data(root: Path | str) -> ProjectData:
    root_path = Path(root).resolve()
    files, snapshot = scan_files_with_snapshot(root_path)
    cache_key = root_path.as_posix()
    cached = _PROJECT_CACHE.get(cache_key)

    if cached and cached.file_snapshot == snapshot:
        _PROJECT_CACHE.move_to_end(cache_key)
        return cached

    module_map = build_python_module_map(files)
    graph, reverse_graph = build_graph_from_files(files, module_map)
    components = find_strongly_connected_components(graph)
    project_data = ProjectData(
        root_path=root_path,
        files=files,
        file_snapshot=snapshot,
        module_map=module_map,
        graph=graph,
        reverse_graph=reverse_graph,
        components=components,
        component_lookup=build_component_lookup(graph, components),
        hubs=rank_hubs(reverse_graph),
    )
    store_project_cache(project_data)
    return project_data


def build_graph(root: Path) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    project_data = get_project_data(root)
    return project_data.graph, project_data.reverse_graph
