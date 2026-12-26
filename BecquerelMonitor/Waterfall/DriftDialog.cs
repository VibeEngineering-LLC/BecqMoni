using System;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using static BecquerelMonitor.WaterfallText;

namespace BecquerelMonitor
{
    internal sealed class DriftDialog : WaterfallAnalysisForm
    {
        readonly string path;
        readonly Func<bool> current;
        internal Action<CancellationToken> ValidateSnapshot { get; set; }
        DriftResult result;
        CancellationTokenSource operation;
        bool closing;

        readonly ComboBox anchor = Choice("driftAnchor", "K-40", "K-40 + Tl-208");
        readonly NumericUpDown window = Minutes("driftWindow", 20), reference = Minutes("driftReference", 60);
        readonly CheckBox extra = Check("driftExtra", "GainExtra"), hold = Check("driftHold609", "GainHold"),
            boundary = Check("driftBoundary", "GainBoundary");
        readonly Button calculate = Command("driftCalculate", "DriftCalculate"),
            save = Command("driftSave", "GainSave"), cancel = Command("driftCancel", "Stop"),
            close = Command("driftClose", "GainClose");
        readonly Label status = Caption("driftStatus", "GainReady"), summary = Caption("driftSummary", "GainReady");
        readonly ProgressBar progress = new ProgressBar { Name = "driftProgress", Anchor = AnchorStyles.Left };
        readonly TabControl tabs = new TabControl { Name = "driftTabs", Dock = DockStyle.Fill };
        readonly Spectrum plot = new Spectrum { Name = "driftPlot", Dock = DockStyle.Fill };
        readonly DataGridView grid = new DataGridView { Name = "driftGrid", Dock = DockStyle.Fill,
            ReadOnly = true, AllowUserToAddRows = false, AllowUserToDeleteRows = false, AllowUserToResizeRows = false,
            MultiSelect = false, RowHeadersVisible = false, VirtualMode = true, BackgroundColor = SystemColors.Window,
            SelectionMode = DataGridViewSelectionMode.FullRowSelect,
            ColumnHeadersHeightSizeMode = DataGridViewColumnHeadersHeightSizeMode.AutoSize };
        readonly TextBox detail = new TextBox { Name = "driftDetail", ReadOnly = true, Multiline = true,
            Dock = DockStyle.Fill, ScrollBars = ScrollBars.Vertical, BackColor = SystemColors.Window };

        static ComboBox Choice(string name, params string[] values)
        {
            var c = new ComboBox { Name = name, DropDownStyle = ComboBoxStyle.DropDownList };
            c.Items.AddRange(values);
            c.SelectedIndex = 0;
            return c;
        }

        static NumericUpDown Minutes(string name, int value) => new NumericUpDown {
            Name = name, Minimum = 1, Maximum = 999999, Value = value, Width = 83 };
        static CheckBox Check(string name, string key) => new CheckBox {
            Name = name, Text = Get(key), AutoSize = true, Checked = true, Anchor = AnchorStyles.Left };
        static Button Command(string name, string key) => new Button {
            Name = name, Text = Get(key), AutoSize = true, UseVisualStyleBackColor = true };
        static Label Caption(string name, string key) => new Label {
            Name = name, Text = Get(key), AutoSize = true, Anchor = AnchorStyles.Left, UseMnemonic = false };
        static FlowLayoutPanel Flow(string name, params Control[] controls)
        {
            var flow = new FlowLayoutPanel { Name = name, AutoSize = true, Dock = DockStyle.Top,
                Margin = Padding.Empty, AutoSizeMode = AutoSizeMode.GrowAndShrink };
            flow.Controls.AddRange(controls);
            return flow;
        }

        static TableLayoutPanel Stack(Control parent, string name, Control fill, params Control[] above)
        {
            var panel = new TableLayoutPanel { Name = name, Dock = DockStyle.Fill, ColumnCount = 1,
                RowCount = above.Length + 1, Margin = Padding.Empty };
            panel.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            foreach (var item in above)
            {
                panel.RowStyles.Add(new RowStyle(SizeType.AutoSize));
                panel.Controls.Add(item, 0, panel.RowStyles.Count - 1);
            }
            panel.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            panel.Controls.Add(fill, 0, above.Length);
            parent.Controls.Add(panel);
            return panel;
        }

        internal DriftDialog(string sourcePath, Func<bool> sourceCurrent)
        {
            path = sourcePath;
            current = sourceCurrent;
            Name = "DriftDialog";
            Text = Get("DriftCorrection") + " — " + Path.GetFileName(path);
            AutoScaleMode = AutoScaleMode.Dpi;
            AutoScaleDimensions = new SizeF(96, 96);
            StartPosition = FormStartPosition.CenterParent;
            ShowInTaskbar = false;
            ClientSize = new Size(1020, 690);
            Padding = new Padding(8);
            var settings = Flow("driftSettings",
                Flow("driftAnchorGroup", Caption("driftAnchorLabel", "GainAnchor"), anchor),
                Flow("driftWindowGroup", Caption("driftWindowLabel", "GainWindow"), window),
                Flow("driftReferenceGroup", Caption("driftReferenceLabel", "GainReferenceTime"), reference));
            var options = Flow("driftOptions", extra, hold, boundary);
            var actions = Flow("driftActions", calculate, save, cancel, close, progress);
            var top = Stack(this, "driftLayout", tabs, Caption("driftWarning", "GainWarning"),
                settings, options, actions, status, summary);
            top.AutoScroll = true;
            tabs.MinimumSize = new Size(440, 270);
            var chart = new TabPage(Get("Sum")) { Name = "driftChart", BackColor = SystemColors.Control };
            var windows = new TabPage(Get("GainWindows")) { Name = "driftWindows", BackColor = SystemColors.Control };
            tabs.TabPages.AddRange(new[] { chart, windows });
            var reset = Command("driftReset", "DriftFullRange");
            reset.Click += (s, e) => plot.ResetRange();
            var peaks = Choice("driftPeaks", Get("DriftFullRange"), "351.9", "609.3", "661.7",
                "1120.3", "1460.8", "1764.5", "2204.2", "2614.5");
            peaks.SelectedIndexChanged += (s, e) =>
            {
                if (peaks.SelectedIndex == 0) plot.ResetRange();
                else plot.FocusPeak(double.Parse(peaks.Text, CultureInfo.InvariantCulture));
            };
            reset.Click += (s, e) => peaks.SelectedIndex = 0;
            Stack(chart, "driftChartLayout", plot, Flow("driftZoom", Caption("driftPeakLabel", "GainPeak"),
                peaks, reset, Caption("driftZoomHint", "GainZoom")));
            var table = Stack(windows, "driftTableLayout", detail, grid);
            table.RowStyles[0] = new RowStyle(SizeType.Percent, 65);
            table.RowStyles[1] = new RowStyle(SizeType.Percent, 35);
            foreach (var key in new[] { "DriftRows", "GainDuration", "DriftStatus", "GainDelta", "GainSigma",
                "GainZero", "GainBreak", "GainLines", "GainFactor" })
            {
                var column = new DataGridViewTextBoxColumn { Name = key, HeaderText = Get(key),
                    SortMode = DataGridViewColumnSortMode.NotSortable };
                grid.Columns.Add(column);
            }
            grid.CellValueNeeded += (s, e) =>
            {
                if (result != null && e.RowIndex >= 0 && e.RowIndex < result.Windows.Count)
                    e.Value = Cell(result.Windows[e.RowIndex], e.ColumnIndex);
            };
            grid.CurrentCellChanged += (s, e) => ShowDetails();
            anchor.SelectedIndexChanged += Changed;
            reference.ValueChanged += Changed;
            window.ValueChanged += Changed;
            extra.CheckedChanged += Changed;
            hold.CheckedChanged += Changed;
            boundary.CheckedChanged += Changed;
            calculate.Click += async (s, e) => await Run(null);
            save.Click += async (s, e) => await ChooseCopy();
            cancel.Click += (s, e) => StopOperation();
            close.Click += (s, e) => Close();
            FormClosing += (s, e) =>
            {
                if (operation == null) return;
                e.Cancel = closing = true;
                StopOperation();
            };
            Shown += (s, e) =>
            {
                var bounds = Screen.FromControl(this).WorkingArea;
                if (Height > bounds.Height || Width > bounds.Width)
                    Bounds = new Rectangle(bounds.Location, new Size(Math.Min(Width, bounds.Width), Math.Min(Height, bounds.Height)));
                int[] widths = { 8, 5, 15, 7, 7, 9, 7, 24, 7 };
                for (int i = 0; i < widths.Length; i++) grid.Columns[i].Width = widths[i] * Font.Height;
                grid.RowTemplate.Height = Font.Height + 9;
            };
            Changed(null, EventArgs.Empty);
        }

        void Changed(object sender, EventArgs e)
        {
            ResetResult();
            status.Text = Get("GainReady");
            hold.Enabled = extra.Checked;
        }

        void ResetResult()
        {
            result = null;
            grid.RowCount = 0;
            detail.Clear();
            summary.Text = "";
            plot.Data = null;
            Busy(false);
        }

        void Busy(bool busy)
        {
            calculate.Enabled = anchor.Enabled = window.Enabled = reference.Enabled = extra.Enabled = boundary.Enabled = !busy;
            hold.Enabled = !busy && extra.Checked;
            save.Enabled = !busy && result?.CanSave == true;
            cancel.Enabled = progress.Visible = busy;
            if (busy) progress.Value = 0;
        }

        void StopOperation()
        {
            if (operation == null) return;
            cancel.Enabled = false;
            operation.Cancel();
            status.Text = Get("GainStopping");
        }

        async Task ChooseCopy()
        {
            if (operation != null || result?.CanSave != true) return;
            using (var picker = new SaveFileDialog { Title = Get("GainSave"), Filter = "ASWF (*.aswf)|*.aswf",
                DefaultExt = "aswf", AddExtension = true, OverwritePrompt = false, RestoreDirectory = true,
                InitialDirectory = Path.GetDirectoryName(path), FileName = Path.GetFileNameWithoutExtension(path) + "-drift.aswf" })
            {
                if (picker.ShowDialog(this) != DialogResult.OK) return;
                if (!string.Equals(Path.GetExtension(picker.FileName), ".aswf", StringComparison.OrdinalIgnoreCase))
                {
                    status.Text = Get("RecordPath");
                    return;
                }
                await Run(picker.FileName);
            }
        }

        async Task Run(string destination)
        {
            if (operation != null) return;
            if (destination == null) ResetResult();
            var options = new DriftOptions { UseTl = anchor.SelectedIndex == 1,
                MaxSeconds = (double)window.Value * 60, ReferenceSeconds = (double)reference.Value * 60,
                ExtraLines = extra.Checked, Hold609 = hold.Checked, DetectBoundary = boundary.Checked };
            var plan = result;
            using (var job = new CancellationTokenSource())
            {
                operation = job;
                Busy(true);
                status.Text = Get("GainHash");
                var token = job.Token;
                IProgress<Tuple<string, int>> updates = new Progress<Tuple<string, int>>(item =>
                {
                    if (operation != job || IsDisposed || token.IsCancellationRequested) return;
                    progress.Value = Math.Max(0, Math.Min(100, item.Item2));
                    status.Text = Format("GainProgress", Get("Gain" + item.Item1), progress.Value);
                });
                void Report(string stage, int percent)
                {
                    if (stage == "Hash" && percent == 0) ValidateSnapshot?.Invoke(token);
                    updates.Report(Tuple.Create(stage, percent));
                }
                try
                {
                    if (!current()) throw new DriftArchiveException("Changed");
                    if (destination == null)
                    {
                        var data = await Task.Run(() => DriftArchive.Analyze(path, options, Report, token), token);
                        token.ThrowIfCancellationRequested();
                        if (!current()) throw new DriftArchiveException("Changed");
                        result = data;
                        grid.RowCount = data.Windows.Count;
                        ShowDetails();
                        plot.Data = result;
                        tabs.SelectedIndex = 0;
                        summary.Text = Format("GainSummary", data.CorrectedRows, data.Rows,
                            data.Rows - data.CorrectedRows, data.Sections, data.Outside);
                        status.Text = Get(data.CanSave ? "GainDone" : "GainNoCorrection");
                    }
                    else
                    {
                        await Task.Run(() => DriftArchive.SaveCopy(plan, destination, Report, token), token);
                        status.Text = Get("GainDoneSave");
                        MessageBox.Show(this, Format("GainOpen", destination), Text, MessageBoxButtons.OK,
                            MessageBoxIcon.Information);
                    }
                }
                catch (OperationCanceledException) { status.Text = Get("Cancelled"); }
                catch (DriftArchiveException ex)
                {
                    if (ex.Code == "Changed" || ex.Code == "Active") ResetResult();
                    status.Text = Get(ex.Code == "Cancelled" ? "Cancelled" : "Gain" + ex.Code);
                    if (!string.IsNullOrEmpty(ex.TemporaryPath))
                        MessageBox.Show(this, status.Text + Environment.NewLine + Format("GainPartial", ex.TemporaryPath),
                            Text, MessageBoxButtons.OK, MessageBoxIcon.Warning);
                }
                catch (Exception ex)
                {
                    ResetResult();
                    status.Text = Get("GainInvalidData");
                    MessageBox.Show(this, status.Text + Environment.NewLine + ex.Message, Text,
                        MessageBoxButtons.OK, MessageBoxIcon.Warning);
                }
                finally
                {
                    operation = null;
                    Busy(false);
                    if (closing) Close();
                }
            }
        }

        static string Number(double value, string format = "0.###") =>
            double.IsNaN(value) || double.IsInfinity(value) ? "—" : value.ToString(format, CultureInfo.InvariantCulture);

        static string Gross(bool available, long count) =>
            available ? count.ToString(CultureInfo.InvariantCulture) : "—";

        static string Cell(DriftWindow w, int col)
        {
            switch (col)
            {
                case 0: return (w.First + 1).ToString(CultureInfo.InvariantCulture) + "–" +
                    (w.Last + 1).ToString(CultureInfo.InvariantCulture);
                case 1: return Number(w.Seconds, "0.######");
                case 2: return Get("Gain" + w.Status);
                case 3: return Number(100 * (Math.Exp(w.LogGain) - 1), "+0.0000;-0.0000;0");
                case 4: return Number(100 * w.SigmaLogGain, "0.0000");
                case 5: return Get(!w.ZeroChecked ? "GainUnchecked" :
                    w.Status == "Conflict" ? "GainConflict" : "GainAgree");
                case 6: return w.Boundary ? Get("GainFound") : "—";
                case 7: return string.Join("   ", w.Lines.Select(l => Number(l.Energy) + " / " +
                    Gross(l.HasGross, l.Gross) + " / " + Number(l.Center)));
                default: return Number(w.Factor, "0.000000");
            }
        }

        void ShowDetails()
        {
            int i = grid.CurrentCell?.RowIndex ?? -1;
            if (result == null || i < 0 || i >= result.Windows.Count) { detail.Clear(); return; }
            var w = result.Windows[i];
            detail.Text = Format("GainDetails", Cell(w, 0), Cell(w, 1), Cell(w, 2), Cell(w, 3),
                Cell(w, 4), Cell(w, 5), Cell(w, 6), Cell(w, 8)) + Environment.NewLine +
                string.Join(Environment.NewLine, w.Lines.Select(l => Format("GainLine", Number(l.Energy),
                    Get(l.Required ? "GainRequired" : "GainOptional"), Gross(l.HasGross, l.Gross), Number(l.Center),
                    Get("Gain" + l.Status), Number(l.ReferenceCenter), Gross(l.HasReferenceGross, l.ReferenceGross),
                    Number(l.SigmaLogGain * 100, "0.0000"))));
        }

        sealed class Spectrum : Control
        {
            DriftResult data;
            double low, high;
            Rectangle area;
            public Spectrum()
            {
                DoubleBuffered = ResizeRedraw = true;
                BackColor = Color.White;
                TabStop = true;
                MouseDown += (s, e) =>
                {
                    Focus();
                    if (data == null) return;
                    if (e.Button == MouseButtons.Right) ResetRange();
                    else if (area.Contains(e.Location)) Zoom(e.X, .5);
                };
                MouseWheel += (s, e) =>
                {
                    if (data != null && area.Contains(e.Location)) Zoom(e.X, e.Delta > 0 ? .6 : 1.7);
                };
            }

            internal DriftResult Data
            {
                set { data = value; ResetRange(); }
            }

            internal void ResetRange()
            {
                area = Rectangle.Empty;
                if (data != null)
                {
                    low = data.Energy[1];
                    high = data.Energy[data.Energy.Length - 2];
                }
                Invalidate();
            }

            internal void FocusPeak(double center)
            {
                if (data == null) return;
                SetRange(center, Math.Max(100, center * .16));
            }

            void Zoom(int x, double factor)
            {
                if (data == null || area.Width <= 0) return;
                double span = high - low;
                SetRange(low + span * (x - area.Left) / area.Width, span * factor);
            }

            void SetRange(double center, double span)
            {
                if (data == null) return;
                double min = data.Energy[1], max = data.Energy[data.Energy.Length - 2];
                span = Math.Min(max - min, Math.Max(span, 2 * (max - min) / data.Energy.Length));
                low = Math.Max(min, Math.Min(max - span, center - span / 2));
                high = low + span;
                Invalidate();
            }

            protected override void OnPaint(PaintEventArgs e)
            {
                base.OnPaint(e);
                area = Rectangle.Empty;
                if (data == null || !(high > low) || double.IsInfinity(high - low))
                {
                    TextRenderer.DrawText(e.Graphics, Get("GainReady"), Font, ClientRectangle,
                        SystemColors.GrayText, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter);
                    return;
                }
                var g = e.Graphics;
                int h = Font.Height, left = h * 6;
                if (Width < left + 9 * h || Height < 7 * h) return;
                area = Rectangle.FromLTRB(left, h * 2, Width - h * 3, Height - h * 3);
                var axis = data.Energy;
                int first = 1, last = axis.Length - 2;
                while (first <= last && axis[first] < low) first++;
                while (last >= first && axis[last] > high) last--;
                long peak = 1;
                for (int i = first; i <= last; i++) peak = Math.Max(peak, Math.Max(data.Before[i], data.After[i]));
                int X(double energy) => area.Left + (int)Math.Round(area.Width * ((energy - low) / (high - low)));
                int Y(long count) => area.Bottom - (int)Math.Round(area.Height * ((double)count / peak));
                void LabelAt(string text, float x, float y, float align)
                {
                    g.DrawString(text, Font, Brushes.Black, x - align * g.MeasureString(text, Font).Width, y);
                }
                LabelAt(Get("Counts"), 2, 2, 0);
                LabelAt(Get("DriftEnergy"), area.Left + area.Width / 2, area.Bottom + h * 1.5f, .5f);
                for (int j = 0; j <= 4; j++)
                {
                    int y = area.Bottom - j * area.Height / 4;
                    g.DrawLine(Pens.Gainsboro, area.Left, y, area.Right, y);
                    LabelAt(Number(peak * (j / 4.0), "G5"), area.Left - 3, y - h / 2, 1);
                    double value = low + (high - low) * (j / 4.0);
                    LabelAt(Number(value, "0.##"), X(value), area.Bottom + 3, .5f);
                }
                g.DrawRectangle(Pens.Gray, area);
                void Trace(long[] values, Color color, bool dashed, string key, int x)
                {
                    using (var pen = new Pen(color, Math.Max(1.5f, h / 8f)))
                    {
                        if (dashed) pen.DashStyle = System.Drawing.Drawing2D.DashStyle.Dash;
                        g.DrawLine(pen, x, h, x + 2 * h, h);
                        LabelAt(Get(key), x + 2 * h + 5, h / 2, 0);
                        if (first == last) g.DrawEllipse(pen, X(axis[first]) - 2, Y(values[first]) - 2, 4, 4);
                        if (first >= last) return;
                        var points = new Point[last - first + 1];
                        for (int k = first; k <= last; k++) points[k - first] = new Point(X(axis[k]), Y(values[k]));
                        g.DrawLines(pen, points);
                    }
                }
                Trace(data.Before, Color.SteelBlue, false, "AnalysisBefore", left);
                Trace(data.After, Color.OrangeRed, true, "AnalysisAfter", left + area.Width / 2);
            }
        }
    }
}
