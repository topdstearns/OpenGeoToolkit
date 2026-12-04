import base64
import copy
import hashlib
import http.client
import json
import math
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from opengeotoolkit.dashboard import DashboardHandler
from opengeotoolkit.receipts import analyze, replay


FIRST = b"\xef\xbb\xbf[[0,0], [2,0], [2,1]]\r\n"
SECOND = b"[[14,12],[14,10],[10,10]]\n"


class ComparisonTests(unittest.TestCase):
    def test_reverse_overlay_and_exact_hashes(self):
        comparison = analyze(FIRST, SECOND, 8, True)
        receipt = comparison["receipt"]
        self.assertEqual(receipt["sha256"]["first"], hashlib.sha256(FIRST).hexdigest())
        self.assertEqual(receipt["result"]["best_direction"], "reverse")
        self.assertAlmostEqual(receipt["result"]["best_cost"], 0)
        self.assertGreater(receipt["result"]["forward_cost"], 0)
        self.assertNotEqual(comparison["original"][0][0], comparison["original"][1][0])
        for a, b in zip(*comparison["aligned"], strict=True):
            self.assertAlmostEqual(math.dist(a, b), 0)
        self.assertTrue(replay(receipt, FIRST, SECOND)["ok"])

    def test_right_angle_control_has_analytical_cost(self):
        result = analyze(b"[[0,0],[1,0]]", b"[[0,0],[0,1]]", 2)["receipt"]["result"]
        self.assertAlmostEqual(result["best_cost"], math.sqrt(2) / 4)
        self.assertIsNone(result["reverse_cost"])

    def test_changed_bytes_or_swapped_inputs(self):
        receipt = analyze(FIRST, SECOND)["receipt"]
        for first in (FIRST + b"\n", b"no longer a route"):
            result = replay(receipt, first, SECOND)
            self.assertFalse(result["ok"])
            self.assertEqual(result["inputs_match"], {"first": False, "second": True})
            self.assertIsNone(result["result_matches"])
        self.assertFalse(replay(receipt, SECOND, FIRST)["ok"])

    def test_changed_scores_are_detected(self):
        receipt = analyze(FIRST, SECOND)["receipt"]
        receipt["result"]["best_cost"] += 0.1
        result = replay(receipt, FIRST, SECOND)
        self.assertTrue(all(result["inputs_match"].values()))
        self.assertFalse(result["result_matches"])

    def test_invalid_receipt_or_options(self):
        receipt = analyze(FIRST, SECOND)["receipt"]
        for field, replacement in (("schema", "unknown"), ("sha256", {"first": "short"}),
                                   ("settings", {"samples": 2, "allow_reverse": "false"})):
            candidate = copy.deepcopy(receipt)
            candidate[field] = replacement
            with self.subTest(field=field), self.assertRaises(ValueError):
                replay(candidate, FIRST, SECOND)
        for samples in (1, 257, 8.0, True):
            with self.subTest(samples=samples), self.assertRaises(ValueError):
                analyze(FIRST, SECOND, samples)

    def test_bad_routes(self):
        for data in (b"\xff", b"{}", b"[1,2]", b"[[false,0],[1,1]]", b"[[0,0],[1e500,1]]"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                analyze(data, SECOND)

    def test_cli_receipt_round_trip_and_exit_codes(self):
        cli = [sys.executable, "-m", "opengeotoolkit"]
        with tempfile.TemporaryDirectory() as temp:
            first, second, receipt = (Path(temp) / name for name in ("a.json", "b.json", "record.json"))
            first.write_bytes(FIRST)
            second.write_bytes(SECOND)
            receipt.write_bytes(subprocess.check_output([*cli, "compare", first, second, "--allow-reverse", "--receipt"]))
            self.assertTrue(json.loads(subprocess.check_output([*cli, "replay", receipt, first, second]))["ok"])
            second.write_bytes(SECOND + b" ")
            failed = subprocess.run([*cli, "replay", receipt, first, second], capture_output=True)
            self.assertEqual(failed.returncode, 1)
            self.assertFalse(json.loads(failed.stdout)["inputs_match"]["second"])


class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), DashboardHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def request(self, method, path, body=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            connection.request(method, path, json.dumps(body) if body is not None else None,
                               {"Content-Type": "application/json"})
            reply = connection.getresponse()
            return reply.status, reply.read()
        finally:
            connection.close()

    def test_dashboard_assets_are_available(self):
        for path, marker in (("/", b"Route comparison"), ("/app.js", b"/api/compare"), ("/style.css", b".workspace")):
            with self.subTest(path=path):
                status, body = self.request("GET", path)
                self.assertEqual(status, 200)
                self.assertIn(marker, body)

    def test_browser_and_cli_engine_agree(self):
        payload = {"first": base64.b64encode(FIRST).decode(), "second": base64.b64encode(SECOND).decode(),
                   "samples": 24, "allow_reverse": True}
        status, body = self.request("POST", "/api/compare", payload)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["receipt"], analyze(FIRST, SECOND, 24, True)["receipt"])

    def test_invalid_upload_has_a_readable_error(self):
        status, body = self.request("POST", "/api/compare", {"first": "invalid"})
        self.assertEqual(status, 400)
        self.assertIn("error", json.loads(body))
