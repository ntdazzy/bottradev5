"""Check the live read-only HTTP surface and every archived broker execution."""
import argparse
import importlib.util
import json
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("review_server", ROOT / "scripts/serve-author-trade-review.py")
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)


class LiveReviewTests(unittest.TestCase):
    def request(self, path, method="GET", headers=None):
        request = Request(URL + path, method=method, headers=headers or {})
        try:
            with urlopen(request, timeout=10) as response:
                return response.status, response.headers, response.read()
        except HTTPError as error:
            return error.code, error.headers, error.read()

    def test_manifest_matches_verified_cash(self):
        status, headers, body = self.request("/api/history")
        result = json.loads(body)
        self.assertEqual(status, 200)
        self.assertEqual(result["snapshot"], ARCHIVE["snapshot"])
        self.assertEqual(result["snapshot"]["closedNet"], round(sum(t["net"] or 0 for t in ARCHIVE["trades"]), 8))
        self.assertEqual(result["snapshot"]["closed"], sum(t["closedMs"] is not None for t in ARCHIVE["trades"]))
        self.assertIn("no-store", headers["Cache-Control"])
        self.assertNotIn(b"account_key", body)
        self.assertNotIn(b"C:\\", body)

    def test_all_position_prices_and_deals_unchanged(self):
        for trade in ARCHIVE["trades"]:
            status, _, body = self.request("/api/trade/" + trade["id"])
            result = json.loads(body)
            self.assertEqual(status, 200)
            self.assertEqual(result, server.data.window(ARCHIVE, trade["id"]))
            self.assertEqual(result["trade"]["deals"][0]["ms"], trade["openedMs"])

    def test_full_chart_is_not_cut_around_a_position(self):
        status, _, body = self.request("/api/chart")
        result = json.loads(body)
        self.assertEqual(status, 200)
        self.assertEqual(result["fromMs"], ARCHIVE["snapshot"]["fromMs"])
        self.assertEqual(result["throughMs"], ARCHIVE["snapshot"]["throughMs"])
        self.assertEqual(result["bars"], ARCHIVE["bars"])
        self.assertEqual(result["quotes"], ARCHIVE["quotes"])
        self.assertEqual(len(result["markers"]), sum(len(t["deals"]) for t in ARCHIVE["trades"]))
        self.assertNotIn(b"account_key", body)

    def test_allowlisted_assets_only(self):
        for path in ("/", "/app.mjs", "/engine.mjs", "/style.css", "/vendor/charts.js", "/vendor/icons.js"):
            self.assertEqual(self.request(path)[0], 200)
        for path in ("/AGENTS.md", "/local/research-telegram/", "/../AGENTS.md", "/%2e%2e/AGENTS.md", "/api/trade/xyz", "/api/trade/0", "/api/history?file=secret"):
            self.assertEqual(self.request(path)[0], 404)

    def test_all_write_methods_rejected(self):
        for method in ("POST", "PUT", "PATCH", "DELETE", "OPTIONS"):
            self.assertEqual(self.request("/api/trade/" + ARCHIVE["trades"][0]["id"], method)[0], 405)

    def test_external_host_or_origin_rejected(self):
        self.assertEqual(self.request("/api/history", headers={"Host": "example.com"})[0], 403)
        self.assertEqual(self.request("/api/history", headers={"Origin": "https://example.com"})[0], 403)
        self.assertEqual(self.request("/api/history", headers={"Sec-Fetch-Site": "cross-site"})[0], 403)

    def test_csp_and_no_execution_credentials(self):
        _, headers, body = self.request("/")
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        for word in (b"trade.Buy", b"trade.Sell", b"OrderSend", b"bot_token", b"password"):
            self.assertNotIn(word, body)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--run", required=True)
    args = parser.parse_args()
    URL = args.url.rstrip("/")
    if not URL.startswith("http://127.0.0.1:"):
        raise ValueError("Tests target loopback only")
    ARCHIVE = server.load_archive(args.run)
    unittest.main(argv=[__file__])
