from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import blast_radius


ASSET_DIR = Path(__file__).with_name("web")


def determine_default_root() -> Path:
    demo_root = Path(__file__).with_name("demo_repo")
    if demo_root.is_dir():
        return demo_root.resolve()
    return Path.cwd().resolve()


def resolve_root_path(raw_root: str | None, default_root: Path) -> Path:
    if raw_root and raw_root.strip():
        return Path(raw_root.strip()).expanduser().resolve()
    return default_root.resolve()


def build_scan_payload(root: Path | str) -> dict[str, object]:
    root_path = Path(root).resolve()
    if not root_path.is_dir():
        raise ValueError(f"Root folder not found: {root_path}")

    project_data = blast_radius.get_project_data(root_path)
    file_items = []
    area_buckets: dict[str, dict[str, object]] = {}

    for relative in sorted(project_data.files):
        area = blast_radius.infer_area(relative)
        is_test = blast_radius.is_test_file(relative)
        file_items.append(
            {
                "path": relative,
                "area": area,
                "is_test": is_test,
            }
        )

        bucket = area_buckets.setdefault(
            area,
            {
                "area": area,
                "file_count": 0,
                "test_count": 0,
            },
        )
        bucket["file_count"] = int(bucket["file_count"]) + 1
        bucket["test_count"] = int(bucket["test_count"]) + int(is_test)

    areas = list(area_buckets.values())
    areas.sort(key=lambda item: (-int(item["file_count"]), str(item["area"])))

    return {
        "root": root_path.as_posix(),
        "files": file_items,
        "areas": areas,
        "stats": {
            "files_scanned": len(file_items),
            "areas": len(areas),
            "test_files": sum(int(item["is_test"]) for item in file_items),
        },
    }


def parse_changed_files(raw_changed_files: object) -> list[str]:
    if raw_changed_files is None:
        return []
    if not isinstance(raw_changed_files, list):
        raise ValueError("changed_files must be a list of file paths.")

    changed_files: list[str] = []
    seen: set[str] = set()
    for item in raw_changed_files:
        if not isinstance(item, str):
            raise ValueError("Each changed file must be a string path.")
        cleaned = item.strip().replace("\\", "/")
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            changed_files.append(cleaned)
    return changed_files


class BlastRadiusHTTPServer(ThreadingHTTPServer):
    def __init__(
        self,
        server_address: tuple[str, int],
        handler_class: type[BaseHTTPRequestHandler],
        default_root: Path,
        asset_dir: Path,
    ) -> None:
        super().__init__(server_address, handler_class)
        self.default_root = default_root.resolve()
        self.asset_dir = asset_dir.resolve()


class BlastRadiusRequestHandler(BaseHTTPRequestHandler):
    server: BlastRadiusHTTPServer

    def do_GET(self) -> None:
        parsed = urlparse(self.path)

        if parsed.path in {"/", "/index.html"}:
            self.serve_asset("index.html", "text/html; charset=utf-8")
            return
        if parsed.path.endswith(".js") and "/" not in parsed.path.strip("/"):
            self.serve_asset(parsed.path.strip("/"), "application/javascript; charset=utf-8")
            return
        if parsed.path == "/styles.css":
            self.serve_asset("styles.css", "text/css; charset=utf-8")
            return
        if parsed.path == "/api/config":
            self.send_json(
                {
                    "default_root": self.server.default_root.as_posix(),
                    "app_name": "Blast Radius Explorer",
                }
            )
            return
        if parsed.path == "/api/scan":
            query = parse_qs(parsed.query)
            try:
                root_path = resolve_root_path(
                    query.get("root", [""])[0],
                    self.server.default_root,
                )
                payload = build_scan_payload(root_path)
            except ValueError as exc:
                self.send_error_json(400, str(exc))
                return
            self.send_json(payload)
            return

        self.send_error_json(404, "Route not found.")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)

        if parsed.path == "/api/analyze":
            self.handle_analyze_request()
            return
        if parsed.path == "/api/report":
            self.handle_report_request()
            return

        self.send_error_json(404, "Route not found.")

    def handle_analyze_request(self) -> None:
        try:
            payload = self.read_json_body()
            root_path = resolve_root_path(payload.get("root"), self.server.default_root)
            changed_files = parse_changed_files(payload.get("changed_files"))
            max_distance = payload.get("max_distance")
            if max_distance == "":
                max_distance = None
            analysis = blast_radius.analyze_codebase(
                root_path,
                changed_files,
                max_distance=max_distance,
            )
        except ValueError as exc:
            self.send_error_json(400, str(exc))
            return

        self.send_json(
            {
                "result": analysis["result"],
                "missing_files": analysis["missing_files"],
            }
        )

    def handle_report_request(self) -> None:
        try:
            payload = self.read_json_body()
            root_path = resolve_root_path(payload.get("root"), self.server.default_root)
            changed_files = parse_changed_files(payload.get("changed_files"))
            max_distance = payload.get("max_distance")
            if max_distance == "":
                max_distance = None
            analysis = blast_radius.analyze_codebase(
                root_path,
                changed_files,
                max_distance=max_distance,
            )
            html = blast_radius.render_html_report(
                analysis["result"], analysis["missing_files"]
            )
        except ValueError as exc:
            self.send_error_json(400, str(exc))
            return

        content = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header(
            "Content-Disposition",
            'attachment; filename="blast_radius_report.html"',
        )
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def serve_asset(self, relative_path: str, content_type: str) -> None:
        asset_path = self.server.asset_dir / relative_path
        if not asset_path.is_file():
            self.send_error_json(404, f"Asset not found: {relative_path}")
            return

        content = asset_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def read_json_body(self) -> dict[str, object]:
        content_length = self.headers.get("Content-Length", "0")
        try:
            length = int(content_length)
        except ValueError as exc:
            raise ValueError("Invalid Content-Length header.") from exc

        raw_body = self.rfile.read(length) if length > 0 else b""
        try:
            payload = json.loads(raw_body.decode("utf-8") or "{}")
        except json.JSONDecodeError as exc:
            raise ValueError("Request body must be valid JSON.") from exc

        if not isinstance(payload, dict):
            raise ValueError("JSON payload must be an object.")
        return payload

    def send_json(self, payload: dict[str, object], status_code: int = 200) -> None:
        content = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def send_error_json(self, status_code: int, message: str) -> None:
        self.send_json({"error": message}, status_code=status_code)

    def log_message(self, format: str, *args: object) -> None:
        return


def create_server(host: str, port: int, default_root: Path | str) -> BlastRadiusHTTPServer:
    return BlastRadiusHTTPServer(
        (host, port),
        BlastRadiusRequestHandler,
        default_root=Path(default_root),
        asset_dir=ASSET_DIR,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the Blast Radius Explorer browser app.")
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Host interface to bind the local server to.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Port to serve the browser app on.",
    )
    parser.add_argument(
        "--root",
        default=str(determine_default_root()),
        help="Default codebase root shown in the browser app.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    server = create_server(args.host, args.port, args.root)
    host, port = server.server_address
    print(
        f"Blast Radius Explorer running at http://{host}:{port} "
        f"with default root {server.default_root.as_posix()}"
    )

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
