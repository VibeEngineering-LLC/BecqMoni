"""Mocks and verdicts of the test runners. No port is ever taken with bind-then-close."""

import os
import re
import socket
import subprocess
import sys
import time

_LISTEN_RE = re.compile(r"LISTENING (?:[\d.]+:)?(\d+)\r?\n")


def held_port():
    """Return (sock, port): a bound-but-not-listening TCP socket holding a port."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    return sock, sock.getsockname()[1]


def started_port(text):
    """Return the port int from the first 'LISTENING …' line, or None if absent."""
    m = _LISTEN_RE.search(text)
    return int(m.group(1)) if m else None


def start_mock(mock_path, mock_args, log_path, out_path, timeout=10.0):
    """Start a mock process; return (proc, out_file, port) or (None, None, None)."""
    out_file = open(out_path, "w", encoding="utf-8")
    cmd = [sys.executable, "-u", mock_path] + list(mock_args) + ["--port", "0", "--log", log_path]
    proc = subprocess.Popen(cmd, stdout=out_file, stderr=subprocess.STDOUT)
    deadline = time.monotonic() + timeout
    while True:
        if proc.poll() is not None:
            proc.kill()
            proc.wait()
            out_file.close()
            return None, None, None
        if time.monotonic() >= deadline:
            proc.kill()
            proc.wait()
            out_file.close()
            return None, None, None
        try:
            with open(out_path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
        except OSError:
            content = ""
        port = started_port(content)
        if port is not None:
            return proc, out_file, port
        time.sleep(0.05)


def lost_log(out_path):
    """True if out_path (None or missing allowed) contains 'MOCK LOG LOST'."""
    if out_path is None:
        return False
    try:
        with open(out_path, "r", encoding="utf-8", errors="replace") as f:
            return "MOCK LOG LOST" in f.read()
    except OSError:
        return False


def verdict(stdout, returncode, mock_lost):
    """True/False = verdict, 'n/a' = nothing checked, None = did not run."""
    if mock_lost:
        return None
    stdout = stdout or ""
    if "RESULT: N/A" in stdout:
        return "n/a"
    if "RESULT: " not in stdout:
        return None
    return returncode == 0


def rest_na(text):
    """True when the output of a REST harness is n/a: a line that starts with 'n/a:' and no check executed.
    A run that checked nothing has not passed; the suite counts it apart, as the TCP suite does."""
    text = text or ""
    has_line = any(line.strip().startswith("n/a:") for line in text.splitlines())
    m = re.search(r"checks executed: (\d+)", text)
    return has_line and (m is None or int(m.group(1)) == 0)


def count_verdicts(results):
    """(passed, n/a) of the results {name: (ok, text)}: ok True with n/a text is n/a, not passed; ok False or None counts as neither."""
    passed = na = 0
    for ok, text in results.values():
        if ok is True and rest_na(text):
            na += 1
        elif ok is True:
            passed += 1
    return passed, na


def failed_names(results):
    """Sorted names from results dict where ok is False (None = did not run, excluded)."""
    return sorted(n for n, (ok, _) in results.items() if ok is False)
