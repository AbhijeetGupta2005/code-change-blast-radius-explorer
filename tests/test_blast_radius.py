from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import blast_radius


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEMO_ROOT = PROJECT_ROOT / "demo_repo"
FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures"


class BlastRadiusAnalyzerTests(unittest.TestCase):
    def setUp(self) -> None:
        blast_radius.clear_project_cache()

    def build_demo_result(self, changed_files: list[str]) -> dict[str, object]:
        graph, reverse_graph = blast_radius.build_graph(DEMO_ROOT)
        components = blast_radius.find_strongly_connected_components(graph)
        component_lookup = blast_radius.build_component_lookup(graph, components)
        distances, parents, missing = blast_radius.bfs_blast_radius(
            changed_files, reverse_graph
        )
        self.assertEqual([], missing)

        result = blast_radius.summarize_results(
            graph,
            reverse_graph,
            changed_files,
            distances,
            parents,
            component_lookup,
        )
        result["root"] = DEMO_ROOT.as_posix()
        result["graph_stats"] = {
            "files_scanned": len(graph),
            "edges": sum(len(neighbors) for neighbors in graph.values()),
            "strongly_coupled_clusters": len(result["coupled_components"]),
            "largest_cluster": max(
                (len(component) for component in result["coupled_components"]),
                default=0,
            ),
            "impacted_edges": len(result["impact_graph"]["edges"]),
        }
        return result

    def test_demo_repo_tracks_direct_dependency_into_main(self) -> None:
        graph, reverse_graph = blast_radius.build_graph(DEMO_ROOT)

        self.assertIn("services/auth.py", graph["app/main.py"])

        distances, parents, missing = blast_radius.bfs_blast_radius(
            ["db/store.py"], reverse_graph
        )

        self.assertEqual([], missing)
        self.assertEqual(2, distances["app/main.py"])
        self.assertEqual(
            ["db/store.py", "services/auth.py", "app/main.py"],
            blast_radius.reconstruct_path("app/main.py", parents),
        )

    def test_max_distance_limits_propagation(self) -> None:
        _, reverse_graph = blast_radius.build_graph(DEMO_ROOT)
        distances, _, _ = blast_radius.bfs_blast_radius(
            ["db/store.py"], reverse_graph, max_distance=1
        )

        self.assertIn("services/auth.py", distances)
        self.assertNotIn("app/main.py", distances)

    def test_relative_python_imports_resolve_correctly(self) -> None:
        graph, reverse_graph = blast_radius.build_graph(FIXTURE_ROOT / "relative_repo")

        self.assertEqual({"pkg/helpers.py"}, graph["pkg/consumer.py"])
        self.assertEqual({"pkg/helpers.py"}, graph["pkg/sub/feature.py"])
        self.assertEqual({"pkg/sub/feature.py"}, graph["pkg/loader.py"])
        self.assertEqual(
            {"pkg/consumer.py", "pkg/sub/feature.py"},
            reverse_graph["pkg/helpers.py"],
        )

    def test_cycle_detection_marks_strongly_coupled_modules(self) -> None:
        graph, reverse_graph = blast_radius.build_graph(FIXTURE_ROOT / "cyclic_repo")
        components = blast_radius.find_strongly_connected_components(graph)
        component_lookup = blast_radius.build_component_lookup(graph, components)
        distances, parents, _ = blast_radius.bfs_blast_radius(["b.py"], reverse_graph)
        result = blast_radius.summarize_results(
            graph,
            reverse_graph,
            ["b.py"],
            distances,
            parents,
            component_lookup,
        )

        self.assertEqual({"a.py", "b.py", "c.py"}, set(component_lookup["a.py"]))

        impacted = {item["file"]: item for item in result["impacted"]}
        self.assertTrue(impacted["a.py"]["in_cycle"])
        self.assertEqual(3, impacted["a.py"]["cycle_size"])
        self.assertTrue(result["coupled_components"])

    def test_js_ts_import_scanner_handles_realistic_module_patterns(self) -> None:
        graph, reverse_graph = blast_radius.build_graph(FIXTURE_ROOT / "js_repo")

        self.assertEqual(
            {
                "lib/runtime.js",
                "lib/helpers.ts",
                "lib/dynamic.ts",
                "lib/side-effect.js",
                "lib/reexport.ts",
            },
            graph["src/index.ts"],
        )
        self.assertEqual({"lib/helpers.ts"}, graph["src/legacy.js"])
        self.assertEqual({"lib/helpers.ts"}, graph["src/types.ts"])
        self.assertEqual(
            {"lib/barrel/index.ts", "src/index.ts", "src/legacy.js", "src/types.ts"},
            reverse_graph["lib/helpers.ts"],
        )
        self.assertNotIn("lib/fake.ts", graph["src/index.ts"])

    def test_js_ts_import_scanner_handles_edge_case_module_patterns(self) -> None:
        graph, reverse_graph = blast_radius.build_graph(FIXTURE_ROOT / "js_repo")

        self.assertEqual(
            {
                "lib/barrel/index.ts",
                "lib/dynamic.ts",
                "lib/runtime.js",
                "lib/with-options.ts",
            },
            graph["src/edge_cases.ts"],
        )
        self.assertIn("src/edge_cases.ts", reverse_graph["lib/barrel/index.ts"])
        self.assertIn("src/edge_cases.ts", reverse_graph["lib/with-options.ts"])

    def test_impacted_area_summary_and_graph_edges_are_generated(self) -> None:
        result = self.build_demo_result(["db/store.py"])
        areas = {item["area"]: item for item in result["impacted_areas"]}
        edges = {
            (item["source"], item["target"])
            for item in result["impact_graph"]["edges"]
        }
        area_nodes = {item["area"]: item for item in result["area_impact_graph"]["nodes"]}
        area_edges = {
            (item["source"], item["target"], item["weight"])
            for item in result["area_impact_graph"]["edges"]
        }

        self.assertEqual(2, areas["services"]["file_count"])
        self.assertEqual(2, areas["tests"]["test_count"])
        self.assertEqual(1, areas["db"]["changed_count"])
        self.assertIn(("db/store.py", "services/auth.py"), edges)
        self.assertIn(("services/auth.py", "app/main.py"), edges)
        self.assertEqual(2, area_nodes["services"]["file_count"])
        self.assertEqual(2, area_nodes["tests"]["test_count"])
        self.assertIn(("db", "services", 2), area_edges)
        self.assertIn(("services", "app", 2), area_edges)
        self.assertIn(("services", "tests", 2), area_edges)

    def test_prioritized_tests_include_scores_and_reasons(self) -> None:
        result = self.build_demo_result(["services/auth.py"])
        prioritized_tests = result["prioritized_tests"]

        self.assertEqual(1, len(prioritized_tests))
        self.assertEqual("tests/test_auth.py", prioritized_tests[0]["file"])
        self.assertEqual("services/auth.py", prioritized_tests[0]["source_change"])
        self.assertGreater(prioritized_tests[0]["priority_score"], 0)
        self.assertTrue(prioritized_tests[0]["reasons"])

    def test_html_report_render_and_write(self) -> None:
        result = self.build_demo_result(["services/auth.py"])
        html = blast_radius.render_html_report(result, [])

        self.assertIn("Impact Graph", html)
        self.assertIn("services/auth.py", html)
        self.assertIn('"impact_graph"', html)
        self.assertIn("priority", html)
        self.assertIn("path:", html)
        self.assertIn(" | ", html)
        self.assertNotIn("â", html)
        self.assertNotIn("€", html)
        self.assertNotIn("¢", html)

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = blast_radius.write_html_report(
                Path(tmpdir) / "report.html", result, []
            )
            self.assertTrue(output_path.is_file())
            written_html = output_path.read_text(encoding="utf-8")
            self.assertIn("Likely Tests To Rerun", written_html)

    def test_result_payload_keeps_expected_contract_keys(self) -> None:
        result = self.build_demo_result(["db/store.py"])

        self.assertEqual(
            {
                "area_impact_graph",
                "changed_files",
                "coupled_components",
                "directly_impacted",
                "graph_stats",
                "impact_graph",
                "impacted",
                "impacted_areas",
                "likely_tests",
                "prioritized_tests",
                "root",
                "transitively_impacted",
            },
            set(result),
        )
        self.assertEqual(
            {
                "dependency_count",
                "dependent_count",
                "distance",
                "area",
                "cycle_size",
                "file",
                "in_cycle",
                "is_test",
                "kind",
                "path_from_change",
                "risk_score",
                "source_change",
            },
            set(result["impact_graph"]["nodes"][0]),
        )
        self.assertEqual(
            {
                "distance",
                "file",
                "path_from_change",
                "priority_score",
                "reasons",
                "risk_score",
                "source_change",
                "source_risk_score",
            },
            set(result["prioritized_tests"][0]),
        )

    def test_scan_skips_heavy_generated_directories(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "src").mkdir()
            (root / "node_modules" / "pkg").mkdir(parents=True)
            (root / ".git" / "hooks").mkdir(parents=True)
            (root / "src" / "main.py").write_text("import helper\n", encoding="utf-8")
            (root / "node_modules" / "pkg" / "ignored.py").write_text(
                "print('ignored')\n",
                encoding="utf-8",
            )
            (root / ".git" / "hooks" / "ignored.py").write_text(
                "print('ignored')\n",
                encoding="utf-8",
            )

            files = blast_radius.scan_files(root)

            self.assertEqual({"src/main.py"}, set(files))

    def test_project_cache_refreshes_when_files_change(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "a.py").write_text("import b\n", encoding="utf-8")
            (root / "b.py").write_text("VALUE = 1\n", encoding="utf-8")

            first_project = blast_radius.get_project_data(root)
            self.assertEqual({"b.py"}, first_project.graph["a.py"])

            updated_content = "import c\n"
            (root / "c.py").write_text("VALUE = 2\n", encoding="utf-8")
            (root / "a.py").write_text(updated_content, encoding="utf-8")

            first_snapshot_entry = first_project.file_snapshot[0]
            a_path = root / "a.py"
            current_stat = a_path.stat()
            if first_snapshot_entry[1] == current_stat.st_mtime_ns:
                a_path.touch()

            refreshed_project = blast_radius.get_project_data(root)

            self.assertIsNot(first_project, refreshed_project)
            self.assertEqual({"c.py"}, refreshed_project.graph["a.py"])
            self.assertIn("c.py", refreshed_project.reverse_graph)

    def test_dependency_cache_reuses_unchanged_file_parses(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "a.py").write_text("import b\n", encoding="utf-8")
            (root / "b.py").write_text("VALUE = 1\n", encoding="utf-8")

            blast_radius.get_project_data(root)
            first_stats = blast_radius.dependency_cache_stats()

            (root / "a.py").write_text("import b\nVALUE = 2\n", encoding="utf-8")
            blast_radius.get_project_data(root)
            second_stats = blast_radius.dependency_cache_stats()

            self.assertEqual(2, first_stats["entries"])
            self.assertEqual(2, second_stats["entries"])


if __name__ == "__main__":
    unittest.main()
