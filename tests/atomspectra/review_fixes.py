"""Review fixes of 2026-12-05 (REST): the scenarios, the mutations that redden them, the mock's port."""
import re

SCENARIOS = [
    ("deferred-stop-stuck", ["--counting", "0", "--valid", "0", "--down-from", "5", "--down-for", "4"]),
    ("rv-rest-channels", None),
    ("rv-wait-close", None),
    ("rv-unhook", None),
    ("rv-auth-kind", None),
]

REAL_ONLY_MIN_CHECKS = {"rv-wait-close": 8, "rv-unhook": 7, "rv-auth-kind": 12}

HARNESS = ["RestHarnessReview.cs"]

MUTATIONS = [
    ("r1-cancel-unchecked",
     "R1: the retry does not look whether a new Start cancelled it",
     [("AtomSpectraRestSession.cs",
       "if (entry.Cancelled) return;",
       ";")],
     "deferred-stop-race", False),
    ("r1-no-wait",
     "R1: a Start does not wait for a deferred -sto being sent",
     [("AtomSpectraRestSession.cs",
       "if (Monitor.TryEnter(entry.SendGate, StopRetryWaitMs)) Monitor.Exit(entry.SendGate);",
       "if (entry.Timer != null) { }")],
     "deferred-stop-inflight", False),
    ("r1-wait-forever",
     "R1: a Start waits without a limit for a deferred -sto",
     [("AtomSpectraRestSession.cs",
       "Monitor.TryEnter(entry.SendGate, StopRetryWaitMs)",
       "Monitor.TryEnter(entry.SendGate, -1)")],
     "deferred-stop-stuck", False),
    ("r3-channels-absent",
     'R3: an unusable "channels" is taken for an absent one',
     [("AtomSpectraRestAcquisition.cs",
       'if (o.ContainsKey("channels") && !WholeField(o, "channels", double.NaN, out declared))',
       'if (o.ContainsKey("channels") && !WholeField(o, "channels", double.NaN, out declared) && (declared = -1) == 0)')],
     "rv-rest-channels", False),
    ("r3-channels-cut", 'R3: a fractional "channels" is cut to a whole number and taken',
     [("AtomSpectraRestAcquisition.cs", 'if (declared >= 0 && declared != AtomSpectraJson.GetNumber(o, "channels", declared))', 'if (declared < -1)')],
     "rv-rest-channels", False),
]

REAL = [
    ("r3-auth-clamped", "an unknown stored authorisation kind is taken for the last one (Bearer)",
     [("AtomSpectraTcpDeviceForm.Rest.cs", "knownAuth ? authKind : 0;", "Math.Max(0, Math.Min(2, authKind));")], "rv-auth-kind"),
    ("r3-auth-silent", "an unknown stored authorisation kind is dropped without a log line",
     [("AtomSpectraTcpDeviceForm.Rest.cs", "if (!knownAuth) AtomSpectraTcpLog.Warn(", "if (!knownAuth && authKind == 12345) AtomSpectraTcpLog.Warn(")], "rv-auth-kind"),
    ("r4-any-close",
     "R4: the wait window refuses every close, a shutdown of Windows too",
     [("AtomSpectraRestUi.cs",
       "if (!done && e.CloseReason == CloseReason.UserClosing) e.Cancel = true;",
       "if (!done) e.Cancel = true;")],
     "rv-wait-close"),
    ("r4-default-result",
     "R4: a wait window closed early gives default(T) as the result",
     [("AtomSpectraRestUi.cs",
       "if (!Volatile.Read(ref finished)) throw",
       "if (!Volatile.Read(ref finished) && error != null) throw")],
     "rv-wait-close"),
    ("r5-hook-stays",
     "R5: closing the session leaves the data age hook",
     [("AtomSpectraTcpDeviceController.Rest.cs",
       "AtomSpectraTcpLog.DataAgeSeconds = null;",
       "{ }")],
     "rv-unhook"),
    ("r5-foreign-hooks",
     "R5: closing a session takes down the client hook of another one",
     [("AtomSpectraTcpDeviceController.Rest.cs",
       "if (hookedClient != null && ReferenceEquals(AtomSpectraRestClient.Current, hookedClient))",
       "if (hookedClient != null)")],
     "rv-unhook"),
]


def started_port(text, port, own):
    """The port of a started mock from its output, None while it has not said it listens. own: the mock took a free port itself."""
    if own:
        m = re.search(r"LISTENING (?:[\d.]+:)?(\d+)\r?\n", text)   # the bridge mock names host:port
        return int(m.group(1)) if m else None
    return port if "LISTENING" in text else None
