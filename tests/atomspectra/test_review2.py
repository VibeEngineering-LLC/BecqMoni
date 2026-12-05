"""unittest suite: contradictory fixtures, bare Join, mock port naming, no port probing."""
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import types
import unittest

# Resolve the stand directory and extend sys.path
STAND = os.path.dirname(os.path.abspath(__file__))
for _p in (STAND, os.path.join(STAND, "mocks")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import mock_rest
import rest_suite
import review_fixes


class ContradictoryFixtureTests(unittest.TestCase):
    """load_cases must reject inconsistent docs and apply overrides correctly."""

    def _write_json(self, doc):
        """Write *doc* as a JSON file in a fresh temp dir; return its path."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = os.path.join(tmp.name, "fixture.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(doc, f)
        return path

    def test_contradictory_file_fails(self):
        """A doc whose total != sum(bins) must raise ValueError for every case form."""
        path = self._write_json({"time": 1, "bins": [1, 0, 0], "total": 5})
        for case in (path, f"{path}|time=3", f"{path}|total=7"):
            with self.subTest(case=case):
                mock_rest.CASES.clear()
                mock_rest.args = types.SimpleNamespace(cases=case)
                with self.assertRaises(ValueError):
                    mock_rest.load_cases()

    def test_total_override_refits(self):
        """Overriding total must rescale bins so their sum equals the new total."""
        bins = mock_rest.reference_bins()
        path = self._write_json({"time": 1, "bins": bins, "total": sum(bins)})
        mock_rest.CASES.clear()
        mock_rest.args = types.SimpleNamespace(cases=f"{path}|total=2500")
        mock_rest.load_cases()
        _, body_bytes, _, _, _, _ = mock_rest.CASES[0]
        body = json.loads(body_bytes)
        self.assertEqual(body["total"], 2500)
        self.assertEqual(sum(body["bins"]), 2500)

    def test_other_override_keeps_bins(self):
        """Overriding time must leave the original bins untouched."""
        bins = mock_rest.reference_bins()
        path = self._write_json({"time": 1, "bins": bins, "total": sum(bins)})
        mock_rest.CASES.clear()
        mock_rest.args = types.SimpleNamespace(cases=f"{path}|time=9")
        mock_rest.load_cases()
        _, body_bytes, _, _, _, _ = mock_rest.CASES[0]
        body = json.loads(body_bytes)
        self.assertEqual(body["bins"], bins)
        self.assertEqual(body["time"], 9)


class NoBareJoinTests(unittest.TestCase):
    """C# harness sources must never contain a bare .Join() call."""

    def test_every_thread_join_has_a_timeout(self):
        bare = []
        harness_dir = os.path.join(STAND, "harness")
        for name in sorted(os.listdir(harness_dir)):
            if not name.endswith(".cs"):
                continue
            fpath = os.path.join(harness_dir, name)
            with open(fpath, "r", encoding="utf-8") as f:
                for lineno, line in enumerate(f, 1):
                    if re.search(r"\.Join\(\s*\)", line):
                        bare.append(f"{name}:{lineno}")
        self.assertEqual(bare, [], f"Found bare .Join() calls: {bare}")


class MockOwnPortTests(unittest.TestCase):
    """Mocks started with --port 0 must self-report a valid listening port."""

    def _start_mock(self, script_name, extra=()):
        """Launch a mock on port 0; poll up to 10 s for its reported port."""
        tmp = tempfile.mkdtemp()
        log = os.path.join(tmp, "mock.log")
        out_path = os.path.join(tmp, "mock.out")
        outfile = open(out_path, "w", encoding="utf-8")
        script = os.path.join(STAND, "mocks", script_name)
        proc = subprocess.Popen(
            [sys.executable, "-u", script, "--port", "0", "--log", log] + list(extra),
            stdout=outfile,
            stderr=subprocess.STDOUT,
        )
        # Ensure cleanup: kill, wait, close output file
        self.addCleanup(outfile.close)   # cleanups run in reverse: kill, wait, close
        self.addCleanup(proc.wait, 10)
        self.addCleanup(proc.kill)

        # Poll the log for the LISTENING line, up to 10 seconds
        deadline = time.monotonic() + 10.0
        port = None
        while time.monotonic() < deadline:
            time.sleep(0.1)
            if proc.poll() is not None:
                break  # process exited prematurely
            with open(out_path, "r", encoding="utf-8") as lf:
                text = lf.read()
            port = review_fixes.started_port(text, 0, True)
            if port is not None:
                break
        return port

    def test_bridge_mock_names_its_port(self):
        """mock_cmd must report a usable TCP port on 127.0.0.1."""
        port = self._start_mock(
            "mock_cmd.py",
            ["--order", "hs", "--period", "0.5", "--cycles", "4", "--connections", "1"],
        )
        self.assertIsNotNone(port, "mock_cmd did not report a port")
        self.assertGreater(port, 0)
        conn = socket.create_connection(("127.0.0.1", port), timeout=5)
        conn.close()

    def test_mdns_mock_names_its_port(self):
        """mock_mdns must report a port reachable on 127.0.0.2/3/4."""
        port = self._start_mock(
            "mock_mdns.py",
            ["--set", "two-new", "--duration", "20"],
        )
        self.assertIsNotNone(port, "mock_mdns did not report a port")
        self.assertGreater(port, 0)
        for ip in ("127.0.0.2", "127.0.0.3", "127.0.0.4"):
            conn = socket.create_connection((ip, port), timeout=5)
            conn.close()


class NoProbedPortTests(unittest.TestCase):
    """rest_suite must not expose port-probing helpers."""

    def test_suite_does_not_probe_and_release_ports(self):
        self.assertFalse(hasattr(rest_suite, "free_port"))
        self.assertFalse(hasattr(rest_suite, "free_port_bm10"))


if __name__ == "__main__":
    unittest.main()
