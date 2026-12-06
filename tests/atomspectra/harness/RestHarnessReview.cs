// Review findings R1 (the bound of the wait), R3, R4, R5: scenarios deferred-stop-stuck, rv-rest-channels, rv-wait-close, rv-unhook.
// rv-wait-close and rv-unhook need the controller or the windows: real build only (the source build prints n/a).

using System;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;
using BecquerelMonitor;

namespace RestHarness
{
    static partial class Program
    {
        [DllImport("user32.dll")]
        static extern IntPtr SendMessage(IntPtr hWnd, int msg, IntPtr wParam, IntPtr lParam);

        static bool RunReview(string scenario)
        {
            switch (scenario)
            {
                case "deferred-stop-stuck":
                    DeferredStopRace(true, true);
                    return true;
                case "rv-rest-channels":
                    RvRestChannels();
                    return true;
                case "rv-wait-close":
                    Type uiType = Type.GetType("BecquerelMonitor.AtomSpectraRestUi, BecquerelMonitor");
                    if (uiType == null)
                    {
                        Console.WriteLine("n/a: the windows are not in this build");
                        return true;
                    }
                    return OnStaThread(() => { RvWaitClose(); return true; });
                case "rv-unhook":
                    if (CtlT == null)
                    {
                        Console.WriteLine("n/a: the controller is not in this build");
                        return true;
                    }
                    RvUnhook();
                    return true;
                case "rv-auth-kind":
                    if (Type.GetType("BecquerelMonitor.AtomSpectraTcpDeviceForm, BecquerelMonitor") == null)
                    {
                        Console.WriteLine("n/a: the windows are not in this build");
                        return true;
                    }
                    return OnStaThread(() => { RvAuthKind(); return true; });
                default:
                    return false;
            }
        }

        // R3: a "channels" that is not a usable number is a broken snapshot, not an absent field.
        static void RvRestChannels()
        {
            Func<string, string> json = extra => "{\"bins\":[" + string.Join(",", Enumerable.Repeat("0", 8192)) + "],\"time\":1" + extra + "}";
            string[] extras =
            {
                ",\"channels\":\"abc\"",
                ",\"channels\":1e20",
                ",\"channels\":-1e20",
                ",\"channels\":nan",
                ",\"channels\":true",
                ",\"channels\":8192.5"
            };
            foreach (string extra in extras)
            {
                string err;
                var r = AtomSpectraRestSpectrum.Parse(json(extra), 0, out err);
                Check(r == null && err != null && err.Contains("channels"), "refused as a broken \"channels\": " + extra + " (" + (err ?? "taken") + ")");
            }
            string ok1;
            Check(AtomSpectraRestSpectrum.Parse(json(""), 0, out ok1) != null, "no \"channels\": the old 8192 answer is still taken");
            string ok2;
            Check(AtomSpectraRestSpectrum.Parse(json(",\"channels\":8192"), 0, out ok2) != null, "\"channels\":8192 is taken");
        }

        // R4: the wait window refuses only the person's close; a shutdown of Windows or a close from outside is let through, and then no default value is passed off as the result.
        static void RvWaitClose()
        {
            Type ui = Type.GetType("BecquerelMonitor.AtomSpectraRestUi, BecquerelMonitor");
            Type app = Type.GetType("BecquerelMonitor.AppUi, BecquerelMonitor");

            FieldInfo probe = app.GetField("Probe", BindingFlags.Public | BindingFlags.Static);
            FieldInfo cur = ui.GetField("currentWait", BindingFlags.NonPublic | BindingFlags.Static);
            MethodInfo run = ui.GetMethod("RunWithWait").MakeGenericMethod(typeof(int));
            Check(probe != null && cur != null, "AppUi.Probe and AtomSpectraRestUi.currentWait exist");
            if (probe == null || cur == null)
            {
                return;
            }

            object oldProbe = probe.GetValue(null);
            probe.SetValue(null, new Func<string, string, string, bool>((a, b, c) => true));

            var main = new Form
            {
                FormBorderStyle = FormBorderStyle.None,
                StartPosition = FormStartPosition.Manual,
                Location = new System.Drawing.Point(-3000, -3000),
                ShowInTaskbar = false
            };
            try
            {
                main.Show();

                // Part A
                bool seen = false;
                bool stayed = false;
                IntPtr shutdown = IntPtr.Zero;
                string endReason = null;
                bool endCancelled = false;
                string closedReason = null;
                string queryReason = null;
                bool queryCancelled = false;
                var workEnded = new ManualResetEventSlim(false);
                Func<int> work = () =>
                {
                    Thread.Sleep(500);
                    var w = (Form)cur.GetValue(null);
                    if (w == null) return -1;
                    seen = true;
                    IntPtr h = (IntPtr)w.Invoke(new Func<IntPtr>(() => w.Handle));
                    SendMessage(h, 0x112, (IntPtr)0xF060, IntPtr.Zero);
                    Thread.Sleep(500);
                    stayed = !w.IsDisposed && (bool)w.Invoke(new Func<bool>(() => w.Visible));
                    w.Invoke(new MethodInvoker(delegate
                    {
                        w.FormClosing += (s, e) => { endReason = e.CloseReason.ToString(); endCancelled = e.Cancel; };
                    }));
                    w.Invoke(new MethodInvoker(delegate
                    {
                        w.FormClosed += (s, e) => { closedReason = e.CloseReason.ToString(); };
                    }));
                    shutdown = SendMessage(h, 0x11, IntPtr.Zero, IntPtr.Zero);
                    queryReason = endReason;
                    queryCancelled = endCancelled;
                    SendMessage(h, 0x16, (IntPtr)1, IntPtr.Zero);
                    Thread.Sleep(300);
                    workEnded.Set();
                    return 42;
                };
                string outcomeA;
                try
                {
                    outcomeA = "returned " + run.Invoke(null, new object[] { work });
                }
                catch (TargetInvocationException ex)
                {
                    outcomeA = ex.InnerException.GetType().Name;
                }
                // the yes to the shutdown closes a modal window at once, so RunWithWait is back while the work may still be in SendMessage
                bool ended = workEnded.Wait(5000);
                Console.WriteLine("shutdown run: " + outcomeA + ", the work thread ended: " + ended);
                Check(seen, "the wait window is open while the work runs");
                Check(stayed, "the person's close (SC_CLOSE) is refused");
                Check(shutdown != IntPtr.Zero, "WM_QUERYENDSESSION is answered yes");
                Check(queryReason == "WindowsShutDown" && !queryCancelled, "the shutdown close is let through (CloseReason " + queryReason + ")");
                Check(closedReason == "WindowsShutDown", "WM_ENDSESSION closes the wait window (FormClosed: " + closedReason + ")");

                // Part C
                int got = (int)run.Invoke(null, new object[] { new Func<int>(() => { Thread.Sleep(200); return 42; }) });
                Check(got == 42, "the result of the work comes back (" + got + ")");

                // Part B
                string outsideReason = null;
                bool outsideCancelled = false;
                Func<int> early = () =>
                {
                    Thread.Sleep(500);
                    var w = (Form)cur.GetValue(null);
                    IntPtr h = (IntPtr)w.Invoke(new Func<IntPtr>(() => w.Handle));
                    w.Invoke(new MethodInvoker(delegate
                    {
                        w.FormClosing += (s, e) => { outsideReason = e.CloseReason.ToString(); outsideCancelled = e.Cancel; };
                    }));
                    SendMessage(h, 0x10, IntPtr.Zero, IntPtr.Zero);
                    Thread.Sleep(1500);
                    return 7;
                };
                string outcomeB;
                try
                {
                    outcomeB = "returned " + run.Invoke(null, new object[] { early });
                }
                catch (TargetInvocationException ex)
                {
                    outcomeB = ex.InnerException.GetType().Name;
                }
                Check(outcomeB == "InvalidOperationException", "a wait window closed from outside before the work ended: an error, not a value (" + outcomeB + ")");
                Check(outsideReason == "TaskManagerClosing" && !outsideCancelled, "a bare WM_CLOSE is not the person's close and is let through (CloseReason " + outsideReason + ")");
                Thread.Sleep(1500);
            }
            finally
            {
                probe.SetValue(null, oldProbe);
                main.Dispose();
            }
        }

        // An unknown stored authorisation kind selects "none" (index 0) and writes one warning line.
        static void RvAuthKind()
        {
            Type t = Type.GetType("BecquerelMonitor.AtomSpectraTcpDeviceForm, BecquerelMonitor");
            FieldInfo comboAuth = t.GetField("comboAuth", BindingFlags.NonPublic | BindingFlags.Instance);

            int warnCount = 0;
            void OnLineAdded(object sender, AtomSpectraTcpLogLine e)
            {
                if (e.Level == AtomSpectraTcpLogLevel.Warn && e.Text.Contains("authorisation"))
                    warnCount++;
            }
            AtomSpectraTcpLog.LineAdded += OnLineAdded;
            try
            {
                foreach (int kind in new[] { 0, 1, 2, 3, -1, 4 })
                {
                    object form = Activator.CreateInstance(t);
                    var cfg = new AtomSpectraTcpDeviceConfig();
                    cfg.RestAuthKind = (AtomSpectraRestAuth)kind;
                    warnCount = 0;
                    t.GetMethod("LoadFormContents").Invoke(form, new object[] { cfg });
                    var combo = (ComboBox)comboAuth.GetValue(form);
                    int index = combo.SelectedIndex;
                    ((IDisposable)form).Dispose();
                    bool known = kind >= 0 && kind <= 2;
                    Check(index == (known ? kind : 0), "stored kind " + kind + ": selected " + index);
                    Check(warnCount == (known ? 0 : 1), "stored kind " + kind + ": " + warnCount + " warning line(s) about the authorisation");
                }
            }
            finally
            {
                AtomSpectraTcpLog.LineAdded -= OnLineAdded;
            }
        }
        // R5: closing the session takes its static hooks down, and only its own.
        static void RvUnhook()
        {
            BindingFlags np = BindingFlags.NonPublic | BindingFlags.Instance;
            MethodInfo open = CtlT.GetMethod("OpenRestSession", np);
            MethodInfo close = CtlT.GetMethod("CloseSession", np);
            Check(open != null && close != null, "the controller has OpenRestSession and CloseSession");
            if (open == null || close == null)
            {
                return;
            }

            var cfg = new AtomSpectraTcpDeviceConfig();
            cfg.Transport = AtomSpectraTransport.Rest;
            cfg.RestUrl = "http://127.0.0.1:1/";

            object a = Activator.CreateInstance(CtlT);
            open.Invoke(a, new object[] { cfg });
            Check(AtomSpectraTcpLog.DataAgeSeconds != null && AtomSpectraRestClient.Current != null, "an open REST session hooks the data age and the current client");

            close.Invoke(a, null);
            Check(AtomSpectraTcpLog.DataAgeSeconds == null, "closed: the data age hook is gone");
            Check(AtomSpectraRestClient.Current == null, "closed: the current client is gone");

            object first = Activator.CreateInstance(CtlT);
            object second = Activator.CreateInstance(CtlT);
            open.Invoke(first, new object[] { cfg });
            open.Invoke(second, new object[] { cfg });
            var age = AtomSpectraTcpLog.DataAgeSeconds;
            var client = AtomSpectraRestClient.Current;
            close.Invoke(first, null);
            Check(ReferenceEquals(AtomSpectraTcpLog.DataAgeSeconds, age), "closing another session keeps the newer data age hook");
            Check(ReferenceEquals(AtomSpectraRestClient.Current, client), "closing another session keeps the newer current client");
            close.Invoke(second, null);
            Check(AtomSpectraTcpLog.DataAgeSeconds == null && AtomSpectraRestClient.Current == null, "the last one closed: both hooks are gone");
        }
    }
}
