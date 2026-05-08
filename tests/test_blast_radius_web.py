from __future__ import annotations

import json
import threading
import time
import unittest
import urllib.parse
import urllib.request
from pathlib import Path

import blast_radius_web
import blast_radius


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEMO_ROOT = PROJECT_ROOT / "demo_repo"


class BlastRadiusWebTests(unittest.TestCase):
    def setUp(self) -> None:
        blast_radius.clear_project_cache()

    def test_build_scan_payload_summarizes_demo_repo(self) -> None:
        payload = blast_radius_web.build_scan_payload(DEMO_ROOT)
        areas = {item["area"]: item for item in payload["areas"]}

        self.assertEqual(DEMO_ROOT.as_posix(), payload["root"])
        self.assertEqual(7, payload["stats"]["files_scanned"])
        self.assertEqual(4, payload["stats"]["areas"])
        self.assertEqual(2, payload["stats"]["test_files"])
        self.assertEqual(2, areas["services"]["file_count"])
        self.assertEqual(2, areas["tests"]["test_count"])

    def test_http_server_serves_scan_analyze_and_report(self) -> None:
        server = blast_radius_web.create_server("127.0.0.1", 0, DEMO_ROOT)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        host, port = server.server_address
        base_url = f"http://{host}:{port}"

        try:
            self.wait_until_ready(base_url)

            with urllib.request.urlopen(f"{base_url}/api/config", timeout=5) as response:
                config = json.loads(response.read().decode("utf-8"))
            self.assertEqual(DEMO_ROOT.as_posix(), config["default_root"])

            with urllib.request.urlopen(f"{base_url}/styles.css", timeout=5) as response:
                css = response.read().decode("utf-8")
                content_type = response.headers.get("Content-Type")
            self.assertIn(":root", css)
            self.assertEqual("text/css; charset=utf-8", content_type)

            for asset_name in ("app.js", "analysis_view.js", "graph.js", "utils.js"):
                with urllib.request.urlopen(f"{base_url}/{asset_name}", timeout=5) as response:
                    script = response.read().decode("utf-8")
                    content_type = response.headers.get("Content-Type")
                self.assertTrue(script.strip())
                self.assertEqual("application/javascript; charset=utf-8", content_type)

            scan_url = (
                f"{base_url}/api/scan?root="
                f"{urllib.parse.quote(DEMO_ROOT.as_posix(), safe='')}"
            )
            with urllib.request.urlopen(scan_url, timeout=5) as response:
                scan_payload = json.loads(response.read().decode("utf-8"))
            self.assertEqual(7, scan_payload["stats"]["files_scanned"])

            analyze_payload = self.post_json(
                f"{base_url}/api/analyze",
                {
                    "root": DEMO_ROOT.as_posix(),
                    "changed_files": ["db/store.py"],
                    "max_distance": 2,
                },
            )
            self.assertIn("impact_graph", analyze_payload["result"])
            self.assertIn("prioritized_tests", analyze_payload["result"])
            self.assertTrue(analyze_payload["result"]["prioritized_tests"][0]["reasons"])
            self.assertEqual(
                ["services/auth.py", "services/user.py"],
                analyze_payload["result"]["directly_impacted"],
            )

            report_request = urllib.request.Request(
                f"{base_url}/api/report",
                data=json.dumps(
                    {
                        "root": DEMO_ROOT.as_posix(),
                        "changed_files": ["services/auth.py"],
                    }
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(report_request, timeout=5) as response:
                report_html = response.read().decode("utf-8")
                content_type = response.headers.get("Content-Type")
            self.assertIn("Impact Graph", report_html)
            self.assertIn("services/auth.py", report_html)
            self.assertEqual("text/html; charset=utf-8", content_type)
        finally:
            server.shutdown()
            thread.join(timeout=5)
            server.server_close()

    def post_json(self, url: str, payload: dict[str, object]) -> dict[str, object]:
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))

    def wait_until_ready(self, base_url: str) -> None:
        last_error: Exception | None = None
        for _ in range(40):
            try:
                with urllib.request.urlopen(f"{base_url}/api/config", timeout=2):
                    return
            except Exception as exc:  # pragma: no cover - retry path
                last_error = exc
                time.sleep(0.05)
        if last_error is not None:
            raise last_error


if __name__ == "__main__":
    unittest.main()
