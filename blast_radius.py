from __future__ import annotations

from blast_radius_core.analysis import (
    bfs_blast_radius,
    build_area_impact_graph,
    build_component_lookup,
    build_impact_graph,
    build_prioritized_tests,
    find_strongly_connected_components,
    rank_hubs,
    reconstruct_path,
    summarize_impacted_areas,
    summarize_results,
)
from blast_radius_core.cli import main, parse_args, print_human_summary
from blast_radius_core.js_ts_parser import (
    extract_js_import_targets,
    parse_js_call_string_argument,
    parse_js_keyword_statement,
    resolve_js_import,
)
from blast_radius_core.project import (
    ProjectData,
    build_graph,
    build_graph_from_files,
    clear_project_cache,
    dependency_cache_stats,
    extract_dependencies,
    get_project_data,
    store_project_cache,
)
from blast_radius_core.python_parser import (
    build_python_module_map,
    collect_python_from_import_dependencies,
    extract_python_dependencies,
    extract_python_dependencies_fallback,
    find_best_python_module,
    resolve_relative_python_module,
)
from blast_radius_core.runner import analyze_codebase, normalize_changed_paths
from blast_radius_core.scan import (
    scan_files,
    scan_files_with_snapshot,
    should_scan,
    should_skip_directory,
)
from blast_radius_core.utils import (
    IGNORED_DIRECTORY_NAMES,
    MAX_PROJECT_CACHE_ENTRIES,
    SOURCE_EXTENSIONS,
    TEST_MARKERS,
    infer_area,
    is_test_file,
    truncate_label,
)
from blast_radius_report import render_html_report, write_html_report


if __name__ == "__main__":
    main()
