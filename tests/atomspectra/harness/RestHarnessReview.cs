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
                ",\"channels\":true"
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
                    shutdown = SendMessage(h, 0x11, IntPtr.Zero, IntPtr.Zero);
                    return 42;
                };
                int got = (int)run.Invoke(null, new object[] { work });
                Check(seen, "the wait window is open while the work runs");
                Check(stayed, "the person's close (SC_CLOSE) is refused");
                Check(shutdown != IntPtr.Zero, "a shutdown of Windows (WM_QUERYENDSESSION) is not refused");
                Check(got == 42, "the result of the work comes back (" + got + ")");

                // Part B
                Func<int> early = () =>
                {
                    Thread.Sleep(500);
                    var w = (Form)cur.GetValue(null);
                    IntPtr h = (IntPtr)w.Invoke(new Func<IntPtr>(() => w.Handle));
                    SendMessage(h, 0x10, IntPtr.Zero, IntPtr.Zero);
                    Thread.Sleep(1500);
                    return 7;
                };
                string outcome;
                try
                {
                    outcome = "returned " + run.Invoke(null, new object[] { early });
                }
                catch (TargetInvocationException ex)
                {
                    outcome = ex.InnerException.GetType().Name;
                }
                Check(outcome == "InvalidOperationException", "a wait window closed from outside before the work ended: an error, not a value (" + outcome + ")");
                Thread.Sleep(1500);
            }
            finally
            {
                probe.SetValue(null, oldProbe);
                main.Dispose();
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
