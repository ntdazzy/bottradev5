"""Serve only verified historical positions and allowlisted assets on loopback."""
import argparse
import importlib.util
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "local/author-portfolio-20261011"
UI = ROOT / "dashboard/trade-review"
VENDOR = WORK / "trade-review-vendor/node_modules"
spec = importlib.util.spec_from_file_location("review_data", ROOT / "scripts/prepare-author-trade-review.py")
data = importlib.util.module_from_spec(spec)
spec.loader.exec_module(data)


def load_archive(run):
    if Path(run).name != run:
        raise ValueError("Use a simple run name")
    folder = WORK / run
    receipt = data.read(folder / "verification.json")
    path = folder / "archive.json"
    if receipt["status"] != "VERIFIED_HISTORY_PACKAGED_NO_NEW_TRADES" or data.sha(path) != receipt["archive_sha256"]:
        raise ValueError("Archive has changed or was not verified")
    for source, digest in receipt.get("inputs_sha256", {}).items():
        if data.sha(source) != digest:
            raise ValueError(f"Chart evidence changed: {Path(source).name}")
    archive = data.read(path)
    if archive["schema"] not in (146, 147) or archive["snapshot"]["authority"] != "READ_ONLY_ARCHIVED_DEMO":
        raise ValueError("Unsupported history format")
    archive["quoteTimes"] = [q[0] for q in archive["quotes"]]
    return archive


def handler(archive, port):
    manifest = {"schema": archive["schema"], "snapshot": archive["snapshot"], "chart": archive.get("chart"),
                "trades": [{k: v for k, v in t.items() if k not in ("journal", "deals")} for t in archive["trades"]]}
    chart = {"fromMs": archive["snapshot"]["fromMs"], "throughMs": archive["snapshot"]["throughMs"],
             "quoteFromMs": archive["quotes"][0][0], "bars": archive["bars"], "quotes": archive["quotes"],
             "nativeHourly": archive.get("nativeHourly", []), "contractSize": archive["snapshot"]["contractSize"],
             "tickSize": archive["snapshot"]["tickSize"],
             "markers": [{"tradeId": t["id"], "index": t["index"], "ms": d["ms"], "price": d["price"],
                          "side": t["side"], "kind": "entry" if d["kind"] == 0 else "exit"}
                         for t in archive["trades"] for d in t["deals"]]}
    assets = {"/": (UI / "index.html", "text/html; charset=utf-8"),
              "/style.css": (UI / "style.css", "text/css; charset=utf-8"),
              "/app.mjs": (UI / "app.mjs", "text/javascript; charset=utf-8"),
              "/engine.mjs": (UI / "engine.mjs", "text/javascript; charset=utf-8"),
              "/vendor/charts.js": (VENDOR / "lightweight-charts/dist/lightweight-charts.standalone.production.js", "text/javascript"),
              "/vendor/icons.js": (VENDOR / "lucide/dist/umd/lucide.min.js", "text/javascript")}
    for path, _ in assets.values():
        if not path.is_file():
            raise ValueError(f"Missing viewer dependency: {path.name}")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            # HTTP paths only; no account journal or credentials are logged.
            print(f"[TRADE_REVIEW] {self.command} {self.path[:120]} {args[1] if len(args) > 1 else ''}", flush=True)

        def send(self, status, body, content_type="application/json; charset=utf-8"):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            if self.command != "HEAD":
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    print("[TRADE_REVIEW] response abandoned by browser", flush=True)

        def do_GET(self):
            if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
                return self.send(403, b'{"error":"LOCAL_HOST_ONLY"}')
            origin = self.headers.get("Origin")
            if self.headers.get("Sec-Fetch-Site") == "cross-site" or (origin and origin not in (f"http://127.0.0.1:{port}", f"http://localhost:{port}")):
                return self.send(403, b'{"error":"LOCAL_ORIGIN_ONLY"}')
            url = urlsplit(self.path)
            if url.query or url.fragment:
                return self.send(404, b'{"error":"NOT_FOUND"}')
            if url.path in assets:
                path, content_type = assets[url.path]
                return self.send(200, path.read_bytes(), content_type)
            if url.path == "/favicon.ico":
                return self.send(204, b"", "image/x-icon")
            if url.path == "/api/history":
                payload = manifest
            elif url.path == "/api/chart":
                payload = chart
            elif url.path.startswith("/api/trade/"):
                position = url.path.removeprefix("/api/trade/")
                if not position.isdecimal() or len(position) > 20:
                    return self.send(404, b'{"error":"NOT_FOUND"}')
                try:
                    payload = data.window(archive, position)
                except KeyError:
                    return self.send(404, b'{"error":"NOT_FOUND"}')
            else:
                return self.send(404, b'{"error":"NOT_FOUND"}')
            self.send(200, json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8"))

        def do_HEAD(self):
            self.do_GET()

        def do_POST(self):
            self.send(405, b'{"error":"READ_ONLY"}')

        do_PUT = do_POST
        do_DELETE = do_POST
        do_PATCH = do_POST
        do_OPTIONS = do_POST

    return Handler


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True)
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    archive = load_archive(args.run)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler(archive, args.port))
    print(f"[TRADE_REVIEW] READY http://127.0.0.1:{args.port}/ closed={archive['snapshot']['closed']} read_only=true", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
