from __future__ import annotations

from pathlib import Path


SOURCE_EXTENSIONS = {".py", ".js", ".jsx", ".ts", ".tsx"}
TEST_MARKERS = ("test_", "_test", ".spec.", ".test.")
IGNORED_DIRECTORY_NAMES = {
    ".git",
    ".hg",
    ".svn",
    ".idea",
    ".mypy_cache",
    ".next",
    ".nuxt",
    ".parcel-cache",
    ".pytest_cache",
    ".ruff_cache",
    ".tox",
    ".turbo",
    ".venv",
    ".vscode",
    "__pycache__",
    "build",
    "coverage",
    "dist",
    "env",
    "node_modules",
    "out",
    "target",
    "temp",
    "tmp",
    "venv",
}
MAX_PROJECT_CACHE_ENTRIES = 6
MAX_DEPENDENCY_CACHE_ENTRIES = 20000


def is_test_file(path: str) -> bool:
    name = Path(path).name
    return any(marker in name for marker in TEST_MARKERS) or "tests" in Path(path).parts


def infer_area(path: str) -> str:
    parts = Path(path).parts
    return parts[0] if len(parts) > 1 else "(root)"


def truncate_label(text: str, limit: int = 26) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."
