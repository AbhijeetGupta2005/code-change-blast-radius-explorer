from __future__ import annotations

import os
from pathlib import Path

from .utils import IGNORED_DIRECTORY_NAMES, SOURCE_EXTENSIONS


def should_scan(path: Path) -> bool:
    return path.suffix in SOURCE_EXTENSIONS


def should_skip_directory(name: str) -> bool:
    return name in IGNORED_DIRECTORY_NAMES


def scan_files_with_snapshot(
    root: Path,
) -> tuple[dict[str, Path], tuple[tuple[str, int, int], ...]]:
    files: dict[str, Path] = {}
    snapshot: list[tuple[str, int, int]] = []

    for current_root, dir_names, file_names in os.walk(root, topdown=True):
        dir_names[:] = [
            name for name in dir_names if not should_skip_directory(name)
        ]

        base_dir = Path(current_root)
        for file_name in file_names:
            path = base_dir / file_name
            if not should_scan(path):
                continue

            try:
                stat_result = path.stat()
            except OSError:
                continue

            relative = path.relative_to(root).as_posix()
            files[relative] = path
            snapshot.append((relative, stat_result.st_mtime_ns, stat_result.st_size))

    snapshot.sort()
    return files, tuple(snapshot)


def scan_files(root: Path) -> dict[str, Path]:
    files, _ = scan_files_with_snapshot(root)
    return files
