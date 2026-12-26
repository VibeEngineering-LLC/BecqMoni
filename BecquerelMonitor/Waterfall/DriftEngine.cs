using System;
using System.Collections.Generic;
using System.Threading;

namespace BecquerelMonitor
{
    internal sealed class DriftOptions
    {
        internal double ReferenceSeconds = 3600, MaxSeconds = 1200;
        internal int KCounts = 500, TlCounts = 200;
        internal bool UseTl = false, ExtraLines = true, Hold609 = true, DetectBoundary = true;
    }

    internal sealed class DriftWindow
    {
        internal long First, Last; // Global, inclusive
        internal double Seconds, Factor = 1, SigmaLogGain = double.NaN, LogGain = double.NaN;
        internal bool Boundary, ZeroChecked;
        internal string Status;
        internal DriftLine[] Lines = new DriftLine[0];
    }

    internal sealed class DriftLine
    {
        internal double Energy, ReferenceCenter = double.NaN, Center = double.NaN;
        internal double ReferenceSigma = double.NaN, Sigma = double.NaN;
        internal double SigmaLogGain = double.NaN, LogGain = double.NaN;
        internal long Gross, ReferenceGross;
        internal bool HasGross, HasReferenceGross;
        internal bool Used, Required;
        internal string Status;
    }

    // Relative correction for a single continuous section. The input is immutable
    // throughout the analysis. read must support repeated reads and fill every bin.
    internal static class DriftEngine
    {
        private const int Cells = 52, Mid = 400, Size = 2 * Mid + 1;
        private const double Step = 0.0001, Width = 2.35482;
        private static readonly double ShapeThreshold = Math.Log(1e6);

        private static bool Finite(double x) => !double.IsNaN(x) && !double.IsInfinity(x);

        // Recover whole ASWF microseconds before accumulating or comparing.
        // Keep the scaled double below 2^51 for sub-half-microsecond error.
        // Even int.MaxValue such rows sum to less than 2^82, within decimal.
        private static decimal Microseconds(double seconds)
        {
            if (!Finite(seconds) || seconds <= 0) return 0;
            double scaled = seconds * 1000000.0;
            if (scaled >= 2251799813685248.0) return 0;
            return (long)Math.Round(scaled, MidpointRounding.AwayFromZero);
        }

        private sealed class Section
        {
            internal double[] Axis, Duration;
            internal long First;
            internal int[] Row;
            internal Action<long, int[]> Reader;
            internal CancellationToken Token;

            internal bool Read(int i)
            {
                Token.ThrowIfCancellationRequested();
                if (Microseconds(Duration[i]) == 0) return false;
                Reader(First + i, Row);
                Token.ThrowIfCancellationRequested();
                for (int j = 0; j < Row.Length; ++j)
                    if (Row[j] < 0) return false;
                return true;
            }

            internal DriftWindow Window(int start, int end, decimal microseconds, string status)
            {
                return new DriftWindow { First = First + start, Last = First + (end - 1),
                    Seconds = (double)(microseconds / 1000000m), Status = status };
            }
        }

        internal static List<DriftWindow> Analyze(double[] energy, long first, double[] seconds,
            Action<long, int[]> read, DriftOptions options, CancellationToken token)
        {
            token.ThrowIfCancellationRequested();
            if (energy == null || energy.Length < 2) throw new ArgumentException(nameof(energy));
            if (seconds == null) throw new ArgumentNullException(nameof(seconds));
            if (first < 0 || (seconds.Length > 0 && first > long.MaxValue - (seconds.Length - 1)))
                throw new ArgumentOutOfRangeException(nameof(first));
            if (read == null) throw new ArgumentNullException(nameof(read));
            if (options == null) throw new ArgumentNullException(nameof(options));
            decimal target = Microseconds(options.ReferenceSeconds);
            decimal cap = Microseconds(options.MaxSeconds);
            if (target == 0 || cap == 0 || options.KCounts <= 0 || options.TlCounts <= 0)
                throw new ArgumentException(nameof(options));
            for (int i = 0; i < energy.Length; ++i)
            {
                if ((i & 4095) == 0) token.ThrowIfCancellationRequested();
                if (!Finite(energy[i]) || (i > 0 && energy[i] <= energy[i - 1]))
                    throw new ArgumentException(nameof(energy));
            }

            var result = new List<DriftWindow>();
            if (seconds.Length == 0) return result;
            var data = new Section { Axis = energy, First = first, Duration = seconds,
                Reader = read, Row = new int[energy.Length], Token = token };
            var training = new long[energy.Length];
            decimal elapsed = 0;
            int start = 0;
            bool missing = false;
            while (start < seconds.Length && elapsed < target)
            {
                if (!data.Read(start)) missing = true;
                else
                    for (int i = 0; i < energy.Length; ++i)
                        training[i] += data.Row[i];
                elapsed += Microseconds(seconds[start]);
                ++start;
            }
            DriftWindow reference = data.Window(0, start, elapsed, "Reference");
            result.Add(reference);
            if (missing || elapsed < target)
                reference.Status = missing ? "MissingData" : "ShortReference";

            var profiles = new List<Profile>();
            if (reference.Status == "Reference")
            {
                profiles.Add(Train(data, training, 1460.8, 1280, 1620, options.KCounts));
                if (options.UseTl)
                    profiles.Add(Train(data, training, 2614.5, 2380, 2800, options.TlCounts));
                if (profiles.Exists(p => !p.Valid)) reference.Status = "InvalidReference";
                else if (options.ExtraLines)
                {
                    // Disjoint training regions. Reserve all of the G3 control
                    // band [500,700] when 609 is held out, including its tails.
                    profiles.Add(Train(data, training, 351.9, 280, 425, 0));
                    if (!options.Hold609)
                    {
                        profiles.Add(Train(data, training, 609.3, 530, 635, 0));
                        profiles.Add(Train(data, training, 661.7, 635, 745, 0));
                    }
                    profiles.Add(Train(data, training, 1120.3, 990, 1250, 0));
                    if (options.UseTl)
                    {
                        profiles.Add(Train(data, training, 1764.5, 1620, 1920, 0));
                        profiles.Add(Train(data, training, 2204.2, 2040, 2375, 0));
                    }
                }
                reference.Lines = profiles.ConvertAll(p => p.Reference).ToArray();
            }
            if (start == seconds.Length) return result;
            if (reference.Status != "Reference")
            {
                decimal remainder = 0;
                for (int i = start; i < seconds.Length; i++)
                {
                    token.ThrowIfCancellationRequested();
                    remainder += Microseconds(seconds[i]);
                }
                result.Add(data.Window(start, seconds.Length, remainder, "InvalidReference"));
                return result;
            }

            profiles.RemoveAll(p => !p.Valid);
            int cut = options.DetectBoundary ? Detect(data, start, profiles[0], cap) : seconds.Length;
            while (start < seconds.Length)
            {
                int limit = start < cut ? cut : seconds.Length;
                int end = start;
                elapsed = 0;
                string status = "InsufficientCounts";
                foreach (Profile p in profiles) p.Clear();
                while (end < limit)
                {
                    decimal dt = Microseconds(seconds[end]);
                    if (end > start && elapsed + dt > cap) break;
                    if (!data.Read(end))
                    {
                        status = "MissingData";
                        elapsed += dt;
                        ++end;
                        break;
                    }
                    elapsed += dt;
                    ++end;
                    bool enough = true;
                    foreach (Profile p in profiles)
                    {
                        p.Add(data.Row);
                        if (p.Gross < p.Minimum) enough = false;
                    }
                    if (elapsed > cap) { status = "OutOfRange"; break; }
                    if (enough) { status = null; break; }
                    if (elapsed >= cap) break;
                }
                DriftWindow w = data.Window(start, end, elapsed, status);
                w.Boundary = start == cut;
                Evaluate(w, profiles, result.Count - 1, token);
                result.Add(w);
                start = end;
            }
            token.ThrowIfCancellationRequested();
            return result;
        }

        // Normal upper tail. Integrate the density about zero by its positive
        // series for small x and evaluate Mills' continued fraction above 3.
        private static double Tail(double x)
        {
            if (x < 0) return 1 - Tail(-x);
            double density = Math.Exp(-0.5 * x * x) / Math.Sqrt(2 * Math.PI);
            if (x > 3)
            {
                double f = 0;
                for (int k = 48; k > 0; --k) f = k / (x + f);
                return density / (x + f);
            }
            double sum = x, term = x;
            for (int k = 3; k < 101; k += 2)
            {
                term *= x * x / k;
                sum += term;
                if (term <= 1e-16 * sum) break;
            }
            return 0.5 - density * sum;
        }

        private static double Mass(double a, double b)
        {
            return a < 0 ? Tail(-b) - Tail(-a) : Tail(a) - Tail(b);
        }

        private static double Integral(double slope, double a, double b)
        {
            double t = slope * (b - a);
            if (Math.Abs(t) < 1e-5)
                return Math.Exp(slope * a) * (b - a) * (1 + t * (0.5 + t / 6));
            return Math.Exp(slope * a) * (Math.Exp(t) - 1) / slope;
        }

        // ROI-v3: 5 keV cells, Gaussian area plus an exponential continuum.
        // Profiling the total Poisson rate gives a four-parameter conditional fit.
        private sealed class TrainingFit
        {
            internal double Low, High, Nominal;
            internal long[] Counts;
            internal long Total;
            internal double Loss(double[] v)
            {
                double mu = v[0], sd = v[1], fraction = v[2], slope = v[3] / 100;
                if (Math.Abs(mu - Nominal) > 0.04 * Nominal || sd < 2.5 ||
                    sd > (High - Low) / 2 || fraction < 0 || fraction > 1 ||
                    Math.Abs(v[3]) > 5) return double.PositiveInfinity;
                double area = fraction / Mass((Low - mu) / sd, (High - mu) / sd);
                double bg = (1 - fraction) / Integral(slope, Low - Nominal, High - Nominal);
                double loss = 0;
                for (int j = 0; j < Counts.Length; j++)
                {
                    if (Counts[j] == 0) continue;
                    double x = Low + j * 5;
                    double prob = area * Mass((x - mu) / sd, (x + 5 - mu) / sd)
                        + bg * Integral(slope, x - Nominal, x + 5 - Nominal);
                    if (!(prob > 0)) return double.PositiveInfinity;
                    loss -= Counts[j] * Math.Log(prob);
                }
                return loss;
            }

            private static double[] Move(double[] center, double[] point, double weight)
            {
                var x = new double[4];
                for (int k = 0; k < 4; k++) x[k] = center[k] + weight * (point[k] - center[k]);
                return x;
            }

            // Nelder-Mead. Reject nonconvergence and fits against the search limits.
            internal double[] Solve(CancellationToken token)
            {
                var simplex = new double[5][];
                var loss = new double[5];
                var initial = new[] { Nominal, (High - Low) / 9, 0.5, -0.5 };
                var steps = new[] { -0.015 * Nominal, -0.3 * initial[1], 0.2, 0.5 };
                for (int i = 0; i < 5; i++)
                {
                    simplex[i] = (double[])initial.Clone();
                    if (i > 0) simplex[i][i - 1] += steps[i - 1];
                    loss[i] = Loss(simplex[i]);
                }
                for (int iteration = 0; iteration < 3000; iteration++)
                {
                    token.ThrowIfCancellationRequested();
                    Array.Sort(loss, simplex);
                    var center = new double[4];
                    double span = 0;
                    for (int k = 0; k < 4; ++k)
                    {
                        for (int i = 0; i < 4; i++)
                        {
                            center[k] += simplex[i][k] * 0.25;
                            span = Math.Max(span, Math.Abs(simplex[i + 1][k] - simplex[0][k]));
                        }
                    }
                    if (span < 1e-6 && Finite(loss[0])) return simplex[0];
                    var trial = Move(center, simplex[4], -1);
                    double cost = Loss(trial);
                    if (cost < loss[0])
                    {
                        var expanded = Move(center, trial, 2);
                        double value = Loss(expanded);
                        if (value < cost) { trial = expanded; cost = value; }
                    }
                    else if (cost >= loss[3])
                    {
                        var contracted = Move(center, cost < loss[4] ? trial : simplex[4], 0.5);
                        double value = Loss(contracted);
                        if (value < Math.Min(cost, loss[4])) { trial = contracted; cost = value; }
                        else
                        {
                            for (int i = 1; i < 5; i++)
                            {
                                simplex[i] = Move(simplex[0], simplex[i], 0.5);
                                loss[i] = Loss(simplex[i]);
                            }
                            continue;
                        }
                    }
                    simplex[4] = trial;
                    loss[4] = cost;
                }
                return null;
            }

            internal double BackgroundLoss()
            {
                // The truncated exponential is an exponential family. Solve for
                // the slope by matching the observed and expected cell means.
                double lo = -5, hi = 5;
                for (int k = 0; k < 48; k++)
                {
                    double mid = (hi + lo) / 2;
                    double mean = 0, norm = 0, observed = 0;
                    for (int j = 0; j < Counts.Length; ++j)
                    {
                        double weight = Math.Exp(j * mid / 20);
                        mean += weight * j;
                        norm += weight;
                        observed += (double)Counts[j] * j;
                    }
                    if (mean / norm < observed / Total) lo = mid;
                    else hi = mid;
                }
                return Loss(new[] { Nominal, 10, 0, (hi + lo) / 2 });
            }
        }

        private sealed class Profile
        {
            internal readonly DriftLine Reference = new DriftLine { Status = "InvalidShape" };
            internal int Minimum, Offset;
            internal int[] Map;
            internal double Mu, Sd, Baseline, Variance;
            internal double[] Signal, Background;
            internal readonly long[] Histogram = new long[Cells];
            internal long Gross;
            internal bool Valid => Reference.Status == "Reference";

            internal void Clear()
            {
                Array.Clear(Histogram, 0, Cells);
                Gross = 0;
            }

            internal void Add(int[] row)
            {
                for (int i = 0; i < Map.Length; ++i)
                {
                    int n = row[Offset + i];
                    Histogram[Map[i]] = checked(Histogram[Map[i]] + n);
                    Gross = checked(Gross + n);
                }
            }

            // Fixed observed band. Integrate the original model over preimages
            // of its cells, normalizing the two hypotheses independently.
            internal void Build(double area, double bg, double slope, CancellationToken token)
            {
                Signal = new double[Cells * Size];
                Background = new double[Cells * Size];
                for (int j = 0; j < Size; j++)
                {
                    if ((j & 31) == 0) token.ThrowIfCancellationRequested();
                    double inv = Math.Exp((Mid - j) * Step);
                    double sum = 0, continuum = 0;
                    for (int i = 0; i < Cells; i++)
                    {
                        int index = j * Cells + i;
                        double a = (Mu + (2.0 * i / Cells - 1) * Width * Sd) * inv - Mu;
                        double b = (Mu + (2.0 * (i + 1) / Cells - 1) * Width * Sd) * inv - Mu;
                        double mass = Integral(slope, a, b);
                        Background[index] = mass;
                        Signal[index] = area * Mass(a / Sd, b / Sd) + bg * mass;
                        continuum += mass;
                        sum += Signal[index];
                    }
                    for (int i = j * Cells; i < (j + 1) * Cells; i++)
                    {
                        Signal[i] = Math.Log(Math.Max(1e-300, Signal[i] / sum));
                        Background[i] = Math.Log(Background[i] / continuum);
                    }
                }
            }

            internal string Estimate(out double log, out double variance, CancellationToken token)
            {
                log = variance = double.NaN;
                if (Gross < Minimum) return "InsufficientCounts";
                if (Gross == 0) return "InvalidShape";
                double best = double.NegativeInfinity, bg = double.NegativeInfinity;
                int pos = 0;
                for (int j = 0; j < Size; ++j)
                {
                    if ((j & 127) == 0) token.ThrowIfCancellationRequested();
                    double ll = 0, background = 0;
                    for (int i = 0; i < Cells; ++i)
                    {
                        int index = j * Cells + i;
                        ll += Histogram[i] * Signal[index];
                        background += Histogram[i] * Background[index];
                    }
                    if (ll > best) { best = ll; pos = j; }
                    bg = Math.Max(bg, background);
                }
                if (!(best - bg > ShapeThreshold)) return "InvalidShape";
                if (pos == 0 || pos == Size - 1) return "OutOfRange";
                double l = 0, r = 0;
                for (int i = 0; i < Cells; ++i)
                {
                    int k = pos * Cells + i;
                    l += Histogram[i] * (Signal[k - Cells] - Signal[k]);
                    r += Histogram[i] * (Signal[k + Cells] - Signal[k]);
                }
                double curvature = -(l + r);
                if (!Finite(curvature) || curvature <= 0) return "Uncertain";
                log = Step * (pos - Mid + Math.Max(-0.5, Math.Min(0.5, (r - l) / (2 * curvature))));
                variance = Step * Step / curvature;
                return Finite(variance) && variance > 0 && Finite(log) ? null : "Uncertain";
            }
        }

        private static int Lower(double[] axis, double value)
        {
            int pos = Array.BinarySearch(axis, value);
            return pos < 0 ? ~pos : pos;
        }

        private static Profile Train(Section data, long[] totals, double energy, int low, int high, int minimum)
        {
            var p = new Profile { Minimum = minimum };
            var line = p.Reference;
            line.Energy = energy;
            line.Required = minimum > 0;
            var axis = data.Axis;
            if (axis[0] > low || axis[axis.Length - 1] < high - 0.5 * (axis[axis.Length - 1] - axis[axis.Length - 2]))
            {
                line.Status = "OutOfRange";
                return p;
            }
            var fit = new TrainingFit { Low = low, High = high, Nominal = energy,
                Counts = new long[(high - low) / 5] };
            for (int i = Lower(axis, low); i < axis.Length && axis[i] < high; i++)
            {
                int cell = (int)((axis[i] - low) / 5);
                checked { fit.Counts[cell] += totals[i]; fit.Total += totals[i]; }
            }
            if (fit.Total < minimum) { line.Status = "InsufficientCounts"; return p; }
            if (fit.Total == 0) return p;
            double[] v = fit.Solve(data.Token);
            if (v == null || !(fit.BackgroundLoss() - fit.Loss(v) > ShapeThreshold)) return p;
            p.Mu = v[0];
            p.Sd = v[1];
            double a = p.Mu - Width * p.Sd, b = p.Mu + Width * p.Sd;
            if (Math.Abs(p.Mu - energy) >= 0.04 * energy - 1e-5 || p.Sd <= 2.50001 ||
                v[2] <= 0 || Math.Abs(v[3]) >= 4.99999 || a < low || b > high)
            {
                line.Status = "OutOfRange";
                return p;
            }
            p.Offset = Lower(axis, a);
            int count = Lower(axis, b) - p.Offset;
            if (count < 5) { line.Status = "OutOfRange"; return p; }
            p.Map = new int[count];
            for (int j = 0; j < count; j++)
            {
                int cell = Math.Min(Cells - 1, (int)((axis[p.Offset + j] - a) * Cells / (b - a)));
                p.Map[j] = cell;
                checked { p.Histogram[cell] += totals[p.Offset + j]; p.Gross += totals[p.Offset + j]; }
            }
            line.ReferenceGross = line.Gross = p.Gross;
            line.HasGross = line.HasReferenceGross = true;
            if (p.Gross < minimum) { line.Status = "InsufficientCounts"; return p; }
            double slope = v[3] / 100;
            double area = v[2] / Mass((low - p.Mu) / p.Sd, (high - p.Mu) / p.Sd);
            double bg = (1 - v[2]) / Integral(slope, low - p.Mu, high - p.Mu);
            p.Build(area, bg, slope, data.Token);
            string error = p.Estimate(out p.Baseline, out p.Variance, data.Token);
            if (error != null) { line.Status = error; return p; }
            line.ReferenceCenter = line.Center = p.Mu * Math.Exp(p.Baseline);
            line.ReferenceSigma = line.Sigma = p.Sd * Math.Exp(p.Baseline);
            line.LogGain = 0;
            line.SigmaLogGain = Math.Sqrt(p.Variance);
            line.Status = "Reference";
            return p;
        }

        // G1 spending per side in blocks of 100 decisions, including refusals.
        private static double Critical(int index)
        {
            double block = 1 + index / 100;
            double probability = 0.01 / (200 * block * (block + 1));
            double lo = 0, hi = 12;
            for (int i = 0; i < 48; ++i)
            {
                double mid = (lo + hi) / 2;
                if (Tail(mid) > probability) lo = mid;
                else hi = mid;
            }
            return hi;
        }

        private static void Evaluate(DriftWindow window, List<Profile> profiles, int index, CancellationToken token)
        {
            var lines = new DriftLine[profiles.Count];
            window.Lines = lines;
            double sum = 0, weight = 0;
            string stop = window.Status;
            for (int i = 0; i < profiles.Count; ++i)
            {
                var p = profiles[i];
                var r = p.Reference;
                var line = new DriftLine { Energy = r.Energy, Required = r.Required,
                    ReferenceCenter = r.Center, ReferenceSigma = r.Sigma,
                    HasReferenceGross = r.HasGross, HasGross = stop != "MissingData",
                    ReferenceGross = r.Gross, Gross = p.Gross, Status = stop };
                lines[i] = line;
                if (stop != null)
                {
                    line.Status = stop == "InsufficientCounts" && p.Gross < p.Minimum
                        ? "InsufficientCounts" : "NotEvaluated";
                    continue;
                }
                double log, variance;
                string error = p.Estimate(out log, out variance, token);
                if (error == null)
                {
                    line.LogGain = log - p.Baseline;
                    line.SigmaLogGain = Math.Sqrt(variance + p.Variance);
                    line.Center = p.Mu * Math.Exp(log);
                    line.Sigma = p.Sd * Math.Exp(log);
                    if (!(line.SigmaLogGain > 0) || !Finite(line.SigmaLogGain)) error = "Uncertain";
                }
                if (error != null)
                {
                    line.Status = error;
                    if (line.Required && window.Status == null) window.Status = error;
                    continue;
                }
                double w = 1 / (variance + p.Variance);
                sum += w * line.LogGain;
                weight += w;
                line.Status = "Valid";
                line.Used = true;
            }
            if (window.Status != null) return;
            if (!Finite(weight) || weight <= 0 || !Finite(sum))
            {
                window.Status = "Uncertain";
                return;
            }
            window.LogGain = sum / weight;
            window.SigmaLogGain = 1 / Math.Sqrt(weight);
            if (!Finite(window.LogGain) || !Finite(window.SigmaLogGain) || window.SigmaLogGain <= 0)
            {
                window.Status = "Uncertain";
                return;
            }

            // Additional veto, not a fit of the offset. A common gain implies
            // equal relative shifts in disjoint bands. One line cannot test it.
            for (int i = 0; i < lines.Length; ++i)
                for (int j = 0; j < i; ++j)
                {
                    var a = lines[i];
                    var b = lines[j];
                    if (!a.Used || !b.Used) continue;
                    window.ZeroChecked = true;
                    double u = Math.Sqrt(a.SigmaLogGain * a.SigmaLogGain + b.SigmaLogGain * b.SigmaLogGain);
                    if (Math.Abs(a.LogGain - b.LogGain) > 1.959963984540054 * u)
                    {
                        window.Status = "Conflict";
                        return;
                    }
                }
            if (Math.Abs(window.LogGain) <= Critical(index) * window.SigmaLogGain)
            {
                window.Status = "NotSignificant";
                return;
            }
            window.Factor = Math.Exp(-window.LogGain);
            window.Status = "Applied";
        }

        // G2 detects at most one change after the reference. Keep only the
        // cumulative duration, K gross and score, never the full row matrix.
        private static int Detect(Section data, int start, Profile k, decimal cap)
        {
            int end = data.Duration.Length;
            int n = end - start;
            if (n < 2) return end;
            double[] score = new double[Cells];
            double mean = 0, variance = 0;
            for (int j = 0; j < Cells; ++j)
            {
                int i = Mid * Cells + j;
                score[j] = (k.Signal[i + Cells] - k.Signal[i - Cells]) / (2 * Step);
                mean += Math.Exp(k.Signal[i]) * score[j];
            }
            for (int j = 0; j < Cells; ++j)
            {
                score[j] -= mean;
                variance += Math.Exp(k.Signal[Mid * Cells + j]) * score[j] * score[j];
            }
            if (!Finite(variance) || variance <= 0) return end;

            var time = new decimal[n + 1];
            var gross = new long[n + 1];
            var sum = new double[n + 1];
            for (int i = 0; i < n; ++i)
            {
                decimal dt = Microseconds(data.Duration[start + i]);
                if (!data.Read(start + i) || dt > cap) return end;
                time[i + 1] = time[i] + dt;
                gross[i + 1] = gross[i];
                sum[i + 1] = sum[i];
                for (int j = 0; j < k.Map.Length; ++j)
                {
                    int count = data.Row[k.Offset + j];
                    gross[i + 1] = checked(gross[i + 1] + count);
                    sum[i + 1] += score[k.Map[j]] * count;
                }
            }
            int left = 0, right = 1, center = 0, a = 0, b = 0;
            double best = 0;
            for (int c = 1; c < n; ++c)
            {
                data.Token.ThrowIfCancellationRequested();
                if (time[c] < cap) continue;
                // Smallest adjacent whole-row intervals reaching the target
                // exposure. For constant five-second rows these are 240 each.
                while (left + 1 < c && time[c] - time[left + 1] >= cap) left++;
                while (right < n && time[right] - time[c] < cap) right++;
                if (time[right] - time[c] < cap) break;
                long x = gross[c] - gross[left], y = gross[right] - gross[c];
                if (x < k.Minimum || y < k.Minimum) continue;
                double delta = (sum[c] - sum[left]) / x - (sum[right] - sum[c]) / y;
                double z = Math.Abs(delta) / Math.Sqrt(variance * (1.0 / x + 1.0 / y));
                if (z > best) { best = z; center = c; a = left; b = right; }
            }
            if (best < 5.5) return end;
            int l = GridPosition(data, k, start + a, start + center);
            int r = GridPosition(data, k, start + center, start + b);
            if (l < 0 || r < 0 || l == r) return end;

            int from = center, to = center;
            while (from > a && time[center] - time[from - 1] <= cap / 2) --from;
            while (to < b && time[to + 1] - time[center] <= cap / 2) ++to;
            int boundary = from;
            double total = 0, maximum = 0;
            for (int i = from; i < to; ++i)
            {
                if (!data.Read(start + i)) return end;
                for (int j = 0; j < k.Map.Length; ++j)
                {
                    int cell = k.Map[j];
                    total += data.Row[k.Offset + j] * (k.Signal[l * Cells + cell] - k.Signal[r * Cells + cell]);
                }
                if (total > maximum) { maximum = total; boundary = i + 1; }
            }
            return start + boundary;
        }

        private static int GridPosition(Section data, Profile k, int start, int end)
        {
            k.Clear();
            for (int i = start; i < end; i++)
            {
                if (!data.Read(i)) return -1;
                k.Add(data.Row);
            }
            double log, variance;
            if (k.Estimate(out log, out variance, data.Token) != null) return -1;
            return Mid + (int)Math.Round(log / Step);
        }
    }
}
