import sys
import os
import io
import unittest
import tempfile
import contextlib
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import run_review_tests
import runner_common
import rest_suite
import run_window_checks
from test_review2 import ContradictoryFixtureTests, NoBareJoinTests, MockOwnPortTests, NoProbedPortTests   # noqa: F401


class StandVerdictTests(unittest.TestCase):

    def test_scenario_that_did_not_run_is_not_a_caught_mutation(self):
        tmp = tempfile.TemporaryDirectory()
        tmpdir = tmp.name

        def fake_build(out_dir, *rest):
            os.makedirs(out_dir, exist_ok=True)

        code = 0
        output = ""
        try:
            with mock.patch.object(run_review_tests, "W", tmpdir), \
                 mock.patch.object(run_review_tests, "build_exe_ref", fake_build), \
                 mock.patch.object(run_review_tests, "build_src", fake_build), \
                 mock.patch.object(run_review_tests, "wait_for_log", return_value=False), \
                 mock.patch.object(run_review_tests.subprocess, "Popen", mock.MagicMock()), \
                 mock.patch.object(run_review_tests.subprocess, "run",
                                  side_effect=FileNotFoundError("no harness")), \
                 mock.patch.object(rest_suite, "run_rest_suite", return_value=True), \
                 mock.patch.object(run_window_checks, "run", return_value=None), \
                 mock.patch.object(sys, "argv", ["x", tmpdir, tmpdir]):
                with contextlib.redirect_stdout(io.StringIO()) as buf:
                    try:
                        run_review_tests.main()
                    except SystemExit as exc:
                        code = exc.code
                    except FileNotFoundError:
                        self.fail("a harness that cannot be started must not crash the suite")
                output = buf.getvalue()
        finally:
            tmp.cleanup()

        for line in output.splitlines():
            if line.startswith("MUTATION "):
                self.assertFalse(
                    line.endswith(": RED"),
                    "a scenario that did not run must not be reported as RED: %r" % line,
                )
        self.assertIn("mutations red: 0/", output)
        self.assertNotEqual(code, 0)

    def test_skip_base_shard_can_be_ok(self):
        tmp = tempfile.TemporaryDirectory()
        tmpdir = tmp.name

        def noop(*args, **kwargs):
            return None

        def fake_run_many(build_dir, scenarios, *a):
            return {n: (False, "red") for n, _ in scenarios}

        try:
            with mock.patch.dict(os.environ, {"REST_SKIP_BASE": "1"}):
                os.environ.pop("REST_NO_SOURCE_MUTATIONS", None)
                with mock.patch.object(rest_suite, "SCENARIOS", [("s1", [])]), \
                     mock.patch.object(rest_suite, "MUTATIONS", [("m1", "d", [], "s1", False)]), \
                     mock.patch.object(rest_suite, "REAL_MUTATIONS", []), \
                     mock.patch.object(rest_suite, "build_ref", noop), \
                     mock.patch.object(rest_suite, "build_src", noop), \
                     mock.patch.object(rest_suite, "run_many", fake_run_many), \
                     mock.patch.object(rest_suite, "run_real_mutations", return_value=True):
                    with contextlib.redirect_stdout(io.StringIO()):
                        result = rest_suite.run_rest_suite(tmpdir, tmpdir, tmpdir)
        finally:
            tmp.cleanup()

        self.assertIs(result, True, "the only mutation is red and the base is skipped on request")

    def test_base_red_still_fails(self):
        tmp = tempfile.TemporaryDirectory()
        tmpdir = tmp.name

        def noop(*args, **kwargs):
            return None

        def fake_run_many(build_dir, scenarios, *a):
            return {n: (False, "red") for n, _ in scenarios}

        try:
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("REST_SKIP_BASE", None)
                os.environ.pop("REST_NO_SOURCE_MUTATIONS", None)
                with mock.patch.object(rest_suite, "SCENARIOS", [("s1", [])]), \
                     mock.patch.object(rest_suite, "MUTATIONS", [("m1", "d", [], "s1", False)]), \
                     mock.patch.object(rest_suite, "REAL_MUTATIONS", []), \
                     mock.patch.object(rest_suite, "build_ref", noop), \
                     mock.patch.object(rest_suite, "build_src", noop), \
                     mock.patch.object(rest_suite, "run_many", fake_run_many), \
                     mock.patch.object(rest_suite, "run_real_mutations", return_value=True), \
                     mock.patch.object(rest_suite, "run_locales", return_value=True):
                    with contextlib.redirect_stdout(io.StringIO()):
                        result = rest_suite.run_rest_suite(tmpdir, tmpdir, tmpdir)
        finally:
            tmp.cleanup()

        self.assertIs(result, False, "the base scenario is red, so the shard must fail")


import glob, json, re, runpy, socket, subprocess, time, types, urllib.request, urllib.error
STAND = os.environ.get("STAND_DIR") or os.path.dirname(os.path.abspath(__file__))
import importlib.util


def load_module(name, path):
    """Load a Python module from a file path via importlib.util."""
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class RecordedCaseTests(unittest.TestCase):
    """S2: the board always reports sum(bins) == total"""

    def test_recorded_files(self):
        pattern = os.path.join(STAND, "fixtures", "responses", "*.json")
        bad = []
        for path in sorted(glob.glob(pattern)):
            with open(path, encoding="utf-8-sig") as f:
                raw = f.read()
            try:
                data = json.loads(raw)
            except ValueError:
                continue
            if "bins" in data and "total" in data:
                if sum(data["bins"]) != data["total"]:
                    bad.append(os.path.basename(path))
        self.assertEqual(bad, [])

    def test_cases_served_to_scenarios(self):
        m = load_module("mock_under_test", os.path.join(STAND, "mocks", "mock_rest.py"))
        bad = set()
        for name, a in rest_suite.SCENARIOS:
            if a is None or "--cases" not in a:
                continue
            m.args = types.SimpleNamespace(cases=a[a.index("--cases") + 1])
            m.CASES.clear()
            m.load_cases()
            for status, body, ct, gz, hang, cut in m.CASES:
                try:
                    data = json.loads(body.decode("utf-8-sig"))
                except ValueError:
                    continue
                if isinstance(data, dict) and "bins" in data and "total" in data:
                    if sum(data["bins"]) != data["total"]:
                        bad.add(name)
        self.assertEqual(sorted(bad), [])

    def test_refit_never_decreases_a_channel(self):
        m = load_module("mock_under_test", os.path.join(STAND, "mocks", "mock_rest.py"))
        ref = m.reference_bins()
        a = m.rescale_bins(ref, 1500)
        b = m.rescale_bins(ref, 2500)
        self.assertEqual(sum(a), 1500)
        self.assertEqual(sum(b), 2500)
        self.assertTrue(all(x <= y for x, y in zip(a, b)))
        self.assertTrue(all(x <= r for x, r in zip(b, ref)))


class MockPortTests(unittest.TestCase):
    """S4: the mock takes its own port and keeps it"""

    def start(self, *extra):
        tmp = tempfile.mkdtemp()
        out_path = os.path.join(tmp, "out.txt")
        out = open(out_path, "w")
        p = subprocess.Popen(
            [sys.executable, "-u", os.path.join(STAND, "mocks", "mock_rest.py"),
             "--port", "0", "--log", os.path.join(tmp, "req.jsonl"),
             "--duration", "30", *extra],
            stdout=out, stderr=subprocess.STDOUT,
        )

        def _kill():
            p.kill()
            p.wait()

        # addCleanup runs LIFO: _kill (registered second) executes before out.close
        self.addCleanup(out.close)
        self.addCleanup(_kill)

        # poll up to 10 s for a complete LISTENING line
        deadline = time.time() + 10
        port = None
        while time.time() < deadline:
            time.sleep(0.05)
            try:
                with open(out_path, "r") as f:
                    text = f.read()
            except (IOError, OSError):
                continue
            m = re.search(r"LISTENING (\d+)\r?\n", text)
            if m:
                port = int(m.group(1))
                break
        if port is None:
            self.fail("no LISTENING line")
        return port

    def get(self, port, path):
        """GET via a proxy-free opener; return HTTP status or raise OSError."""
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            resp = opener.open("http://127.0.0.1:{}{}".format(port, path), timeout=10)
            return resp.getcode()
        except urllib.error.HTTPError as e:
            return e.code

    def test_port_zero_is_named(self):
        port = self.start()
        self.assertGreater(port, 0)
        self.assertIn(self.get(port, "/api/spectrum.json"), (200, 404))

    def test_number_is_kept_while_refusing(self):
        port = self.start("--down-from", "0.5", "--down-for", "6")
        self.get(port, "/__sync")          # starts the mock's timeline
        time.sleep(1.5)                    # inside the down window (Windows retries a refused connect for ~2 s)
        with self.assertRaises(OSError):
            self.get(port, "/api/spectrum.json")
        # the port must remain bound: a second mock cannot grab it
        s = socket.socket()
        try:
            with self.assertRaises(OSError):
                s.bind(("127.0.0.1", port))
        finally:
            s.close()
        time.sleep(4.5)                    # window has elapsed
        self.assertIn(self.get(port, "/api/spectrum.json"), (200, 404))

    def test_half_written_line_is_not_a_port(self):
        import review_fixes
        self.assertIsNone(review_fixes.started_port("LISTENING 51", 0, True))
        self.assertEqual(review_fixes.started_port("LISTENING 5123\n", 0, True), 5123)
        self.assertEqual(review_fixes.started_port("LISTENING 7\n", 99, False), 99)


class WindowMutantExitTests(unittest.TestCase):
    """S10: a survived or unchecked window mutant is not a pass"""

    def run_script(self, verdict):
        with mock.patch.object(rest_suite, "build_real_mutant", return_value="exe"), \
             mock.patch.object(run_window_checks, "run", return_value=verdict), \
             mock.patch.object(sys, "argv", ["x", "src", "work"]), \
             contextlib.redirect_stdout(io.TextIOWrapper(io.BytesIO(), encoding="utf-8")):   # the script calls reconfigure()
            try:
                runpy.run_path(os.path.join(STAND, "run_window_mutants.py"), run_name="__main__")
                return 0
            except SystemExit as e:
                return e.code

    def test_unchecked_mutants_fail(self):
        self.assertNotEqual(self.run_script(None), 0)

    def test_survived_mutants_fail(self):
        self.assertNotEqual(self.run_script(True), 0)

    def test_all_red_passes(self):
        self.assertEqual(self.run_script(False), 0)


class RestNaTests(unittest.TestCase):
    """round 4: a REST scenario that ran no check (n/a on the source build) is counted apart, never as a pass"""

    NA = "n/a: the controller is not in this build\nchecks executed: 0\nPASS f5-ctl-calib\n"
    GOOD = "ok\nchecks executed: 12\nPASS f5-ctl-calib\n"
    MENTION = "check: two boards found (incomplete n/a)\nchecks executed: 5\nPASS bm10\n"

    def test_na_text_is_na(self):
        self.assertTrue(runner_common.rest_na(self.NA))

    def test_executed_checks_are_not_na(self):
        self.assertFalse(runner_common.rest_na(self.GOOD))
        self.assertFalse(runner_common.rest_na(self.MENTION))

    def test_count_verdicts_keeps_na_out_of_passed(self):
        res = {"a": (True, self.GOOD), "b": (True, self.NA), "c": (False, "FAIL"), "d": (None, "no mock")}
        self.assertEqual(runner_common.count_verdicts(res), (1, 1))

    def test_print_results_does_not_say_pass_for_na(self):
        name = rest_suite.SCENARIOS[0][0]
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            rest_suite.print_results("T", {name: (True, self.NA)})
        self.assertIn("n/a", buf.getvalue())
        self.assertNotIn("PASS", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
