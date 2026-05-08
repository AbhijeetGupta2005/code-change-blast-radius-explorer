from __future__ import annotations

import ast
import re
from pathlib import Path


PY_IMPORT_RE = re.compile(r"^\s*import\s+([a-zA-Z_][\w\.]*)", re.MULTILINE)
PY_FROM_RE = re.compile(
    r"^\s*from\s+([\.]*[a-zA-Z_]?[\w\.]*)\s+import\s+([a-zA-Z_*][\w\.,\s]*)",
    re.MULTILINE,
)


def build_python_module_map(files: dict[str, Path]) -> dict[str, str]:
    module_map: dict[str, str] = {}
    for relative in files:
        path = Path(relative)
        if path.suffix != ".py":
            continue

        parts = list(path.with_suffix("").parts)
        if parts[-1] == "__init__":
            module_name = ".".join(parts[:-1])
        else:
            module_name = ".".join(parts)

        if module_name:
            module_map[module_name] = relative
    return module_map


def find_best_python_module(module_name: str, module_map: dict[str, str]) -> str | None:
    if not module_name:
        return None

    parts = module_name.split(".")
    for end in range(len(parts), 0, -1):
        candidate = ".".join(parts[:end])
        if candidate in module_map:
            return module_map[candidate]
    return None


def resolve_relative_python_module(
    importer: str, module_name: str | None, level: int
) -> str:
    if level == 0:
        return module_name or ""

    importer_parts = list(Path(importer).with_suffix("").parts[:-1])
    keep = max(0, len(importer_parts) - (level - 1))
    importer_parts = importer_parts[:keep]
    if module_name:
        importer_parts.extend(module_name.split("."))
    return ".".join(importer_parts)


def collect_python_from_import_dependencies(
    module_base: str,
    imported_names: list[str],
    module_map: dict[str, str],
) -> set[str]:
    dependencies: set[str] = set()
    resolved_children = False

    for imported_name in imported_names:
        if imported_name == "*":
            continue
        candidate_name = ".".join(part for part in (module_base, imported_name) if part)
        resolved_child = find_best_python_module(candidate_name, module_map)
        if resolved_child:
            dependencies.add(resolved_child)
            resolved_children = True

    if "*" in imported_names or not resolved_children:
        resolved_base = find_best_python_module(module_base, module_map)
        if resolved_base:
            dependencies.add(resolved_base)

    return dependencies


def extract_python_dependencies(
    relative: str, text: str, module_map: dict[str, str]
) -> set[str]:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return extract_python_dependencies_fallback(relative, text, module_map)

    dependencies: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                resolved = find_best_python_module(alias.name, module_map)
                if resolved:
                    dependencies.add(resolved)
        elif isinstance(node, ast.ImportFrom):
            module_base = resolve_relative_python_module(relative, node.module, node.level)
            imported_names = [alias.name for alias in node.names]
            dependencies.update(
                collect_python_from_import_dependencies(
                    module_base, imported_names, module_map
                )
            )

    return dependencies


def extract_python_dependencies_fallback(
    relative: str, text: str, module_map: dict[str, str]
) -> set[str]:
    dependencies: set[str] = set()

    for match in PY_IMPORT_RE.finditer(text):
        resolved = find_best_python_module(match.group(1), module_map)
        if resolved:
            dependencies.add(resolved)

    for match in PY_FROM_RE.finditer(text):
        raw_module = match.group(1)
        imported_names = [
            item.strip().split(" as ", maxsplit=1)[0]
            for item in match.group(2).split(",")
            if item.strip()
        ]

        if raw_module.startswith("."):
            level = len(raw_module) - len(raw_module.lstrip("."))
            module_name = raw_module.lstrip(".") or None
            module_base = resolve_relative_python_module(relative, module_name, level)
        else:
            module_base = raw_module

        dependencies.update(
            collect_python_from_import_dependencies(
                module_base, imported_names, module_map
            )
        )

    return dependencies
