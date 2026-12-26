using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Threading;
using ArchiveReader = Aswf.AswfReader;
using ArchiveRow = Aswf.Spectrum;

namespace BecquerelMonitor
{
    internal sealed class DriftArchiveException : Exception
    {
        internal readonly string Code, TemporaryPath;

        internal DriftArchiveException(string code, string detail = null, Exception cause = null,
            string temporaryPath = null) : base(detail ?? code, cause)
        {
            Code = code;
            TemporaryPath = temporaryPath;
        }
    }

    internal sealed class DriftResult
    {
        internal readonly string Path;
        internal readonly double[] Energy;
        internal readonly long[] Before, After;
        internal readonly List<DriftWindow> Windows;
        internal readonly int Sections;
        internal readonly long Outside, CorrectedRows;
        internal long Rows => factors.Length;
        internal bool CanSave => CorrectedRows > 0;

        // The UI may filter or sort its view. Never take correction factors from
        // editable controls or replay a modified list of windows at export.
        readonly double[] factors;
        readonly byte[] digest;

        internal DriftResult(string path, byte[] hash, double[] axis, List<DriftWindow> windows,
            int sections, long[] before, long[] after, double[] plan, long outside, long corrected)
        {
            Path = path;
            digest = hash;
            Energy = axis;
            Windows = windows;
            Sections = sections;
            Before = before;
            After = after;
            factors = plan;
            Outside = outside;
            CorrectedRows = corrected;
        }

        internal bool Matches(byte[] hash) => digest.SequenceEqual(hash);
        internal double Factor(int index) => factors[index];
    }

    internal static class DriftArchive
    {
        sealed class Progress
        {
            readonly Action<string, int> report;
            internal readonly CancellationToken Token;
            string lastStage;
            int lastPercent;

            internal Progress(Action<string, int> report, CancellationToken token)
            {
                this.report = report;
                Token = token;
            }

            internal void Update(string stage, long position, long total)
            {
                Token.ThrowIfCancellationRequested();
                int percent = (int)(100.0 * position / Math.Max(1, total));
                if (lastStage == stage && percent <= lastPercent) return;
                lastStage = stage;
                lastPercent = percent;
                report?.Invoke(stage, percent);
                Token.ThrowIfCancellationRequested();
            }
        }

        static string LocalPath(string path)
        {
            string full = Path.GetFullPath(path);
            if (full.StartsWith(@"\\", StringComparison.Ordinal) || full.IndexOf(':', 2) >= 0 ||
                new DriveInfo(Path.GetPathRoot(full)).DriveType == DriveType.Network)
                throw new DriftArchiveException("Unsupported", "Local files only.");
            return full;
        }

        static FileStream LockSource(string path)
        {
            if (WaterfallRecording.IsWriting(path)) throw new DriftArchiveException("Active");
            try
            {
                return new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read, 65536);
            }
            catch (IOException ex) when ((ex.HResult & 65535) == 32)
            {
                throw new DriftArchiveException("Active", ex.Message, ex);
            }
        }

        static byte[] Hash(FileStream file, Progress progress)
        {
            using (var sha = SHA256.Create())
            {
                long size = file.Length;
                var block = new byte[256 * 1024];
                file.Position = 0;
                progress.Update("Hash", 0, size);
                int n;
                while ((n = file.Read(block, 0, block.Length)) > 0)
                {
                    sha.TransformBlock(block, 0, n, block, 0);
                    progress.Update("Hash", file.Position, size);
                }
                if (file.Position != size) throw new DriftArchiveException("Changed");
                sha.TransformFinalBlock(block, 0, 0);
                file.Position = 0;
                return sha.Hash;
            }
        }

        static ArchiveReader Open(FileStream file, Progress progress)
        {
            progress.Token.ThrowIfCancellationRequested();
            file.Position = 16;
            int flags = file.ReadByte();
            file.Position = 0;
            return new ArchiveReader(file, flags >= 0 && (flags & 2) != 0,
                checkCancellation: progress.Token.ThrowIfCancellationRequested);
        }

        static double[] Axis(ArchiveReader file)
        {
            if (!file.IsComplete || file.IncompleteTailBytes != 0 || file.HasAmbiguousTail)
                throw new DriftArchiveException("Incomplete");
            // Bound identity tracking, time vectors and the export plan. The
            // indexed SDK writer has the same hard limit (Aswf.cs, Append).
            if (file.RowCount == 0 || file.RowCount > 2000000)
                throw new DriftArchiveException("Unsupported", "Expected 1..2000000 spectra.");
            var cal = file.PrimaryCalibration;
            if (cal.Length < 2 || file.Channels < 4) throw new DriftArchiveException("Calibration");
            var axis = new double[file.Channels];
            for (int i = 0; i < axis.Length; i++)
            {
                double e = 0;
                for (int j = cal.Length - 1; j >= 0; j--) e = e * i + cal[j];
                if (double.IsNaN(e) || double.IsInfinity(e) || i > 0 &&
                    (e <= axis[i - 1] || double.IsInfinity(e - axis[i - 1])))
                    throw new DriftArchiveException("Calibration");
                axis[i] = e;
            }
            return axis;
        }

        static IEnumerable<ArchiveRow> StrictRows(ArchiveReader file)
        {
            var meta = file.Metadata;
            AswfV7Reader.ValidateMetadata(file, meta, out var history);
            // VerifyLive checks segment continuity itself. ReadAll validates
            // indexed identities but not their order within a segment.
            var segment = file.Mask < 3 && Equals(meta["kind"], "segment")
                ? new Aswf.LiveIdentities() : null;
            var rows = file.Mask < 3 ? file.ReadAll() :
                file.VerifyLive(new Aswf.LiveIdentities(), new Aswf.SensorUnits(), 0, new uint[file.Channels]);
            foreach (var row in rows)
            {
                segment?.Add(row, true);
                // Apply the same imported history and clock checks as the
                // document reader, both on input and on the completed copy.
                AswfV7Reader.Decode(row, history);
                yield return row;
            }
        }

        static bool Usable(ArchiveRow row)
        {
            if (row.EndTicks == long.MinValue || row.DurationUs == 0) return false;
            if (row.Fields.TryGetValue(4, out var flags) || row.Fields.TryGetValue(0x800a, out flags))
            {
                if ((BitConverter.ToUInt16(flags, 0) & 0x9045) != 0 || flags.Length == 10 ||
                    BitConverter.ToUInt16(flags, 2) != 0 || BitConverter.ToUInt32(flags, 4) != 0)
                    return false;
            }
            return true;
        }

        static bool Continuous(ArchiveRow previous, ArchiveRow row)
        {
            if (row.Session != previous.Session || row.Sequence != unchecked(previous.Sequence + 1) ||
                row.EndTicks < previous.EndTicks) return false;
            // Explicit boundaries are exact. Only inferred starts may have
            // one-second quantisation of the recorded end timestamps.
            if (row.Fields.TryGetValue(5, out var start))
                return BitConverter.ToInt64(start, 0) == previous.EndTicks;
            decimal elapsed = row.Fields.TryGetValue(7, out var real)
                ? BitConverter.ToUInt64(real, 0) : row.DurationUs;
            decimal gap = (decimal)row.EndTicks - previous.EndTicks - 10m * elapsed;
            return Math.Abs(gap) <= TimeSpan.TicksPerSecond;
        }

        sealed class Cursor : IDisposable
        {
            readonly ArchiveReader file;
            readonly uint[] buffer;
            readonly Progress progress;
            IEnumerator<ArchiveRow> rows;
            long next;

            internal Cursor(ArchiveReader file, Progress progress)
            {
                this.file = file;
                this.progress = progress;
                buffer = new uint[file.Channels];
            }

            internal void Read(long index, int[] bins)
            {
                progress.Update("Analyze", index, (long)file.RowCount);
                if (rows == null || index != next)
                {
                    rows?.Dispose();
                    rows = file.ReadSliceCore(checked((ulong)index), file.RowCount, buffer).GetEnumerator();
                }
                if (!rows.MoveNext() || rows.Current.Index != (ulong)index)
                    throw new DriftArchiveException("Changed");
                Buffer.BlockCopy(rows.Current.Counts, sizeof(int), bins, 0, bins.Length * sizeof(int));
                next = index + 1;
            }

            public void Dispose() => rows?.Dispose();
        }

        internal static DriftResult Analyze(string path, DriftOptions options, Action<string, int> progress,
            CancellationToken token)
        {
            try
            {
                var reporter = new Progress(progress, token);
                token.ThrowIfCancellationRequested();
                path = LocalPath(path);
                using (var stream = LockSource(path))
                {
                    var hash = Hash(stream, reporter);
                    using (var file = Open(stream, reporter))
                        return AnalyzeLocked(path, hash, file, options, reporter);
                }
            }
            catch (OperationCanceledException) { throw; }
            catch (DriftArchiveException) { throw; }
            catch (Exception ex) { throw Failure(ex, null); }
        }

        static DriftResult AnalyzeLocked(string path, byte[] hash, ArchiveReader file, DriftOptions options,
            Progress progress)
        {
            var axis = Axis(file);
            int count = checked((int)file.RowCount);
            var duration = new double[count];
            var missing = new bool[count];
            var starts = new List<int>();
            var ids = file.Mask < 3 ? new HashSet<ulong>() : null;
            ArchiveRow previous = null;
            int index = 0;
            foreach (var row in StrictRows(file))
            {
                progress.Update("Scan", index, count);
                if (row.Grid != 0 || row.Counts.Length != axis.Length)
                    throw new DriftArchiveException("Unsupported", "Grid " + row.Grid.ToString(CultureInfo.InvariantCulture));
                if (ids != null && !ids.Add(((ulong)row.Session << 32) | row.Sequence))
                    throw new DriftArchiveException("Duplicate", index.ToString(CultureInfo.InvariantCulture));
                // Limits of this correction model, independent of the file format.
                // Real time is stored in microseconds. Endpoints may be quantised
                // to whole seconds, but cannot enclose positive exposure in zero time.
                if (row.DurationUs >= (1UL << 51))
                    throw new DriftArchiveException("Timing", index.ToString(CultureInfo.InvariantCulture));
                bool hasReal = row.Fields.TryGetValue(7, out var elapsed);
                ulong realUs = hasReal ? BitConverter.ToUInt64(elapsed, 0) : 0;
                if (hasReal && row.DurationUs > realUs)
                    throw new DriftArchiveException("Timing", index.ToString(CultureInfo.InvariantCulture));
                if (row.EndTicks != long.MinValue && row.Fields.TryGetValue(5, out var start))
                {
                    decimal span = (decimal)row.EndTicks - BitConverter.ToInt64(start, 0);
                    if (span < 0 || (span == 0 && row.DurationUs > 0) ||
                        10m * row.DurationUs > span + TimeSpan.TicksPerSecond ||
                        (hasReal && Math.Abs(span - 10m * realUs) > TimeSpan.TicksPerSecond))
                        throw new DriftArchiveException("Timing", index.ToString(CultureInfo.InvariantCulture));
                }
                duration[index] = row.DurationUs / 1000000.0;
                missing[index] = !Usable(row);
                if (missing[index] || previous == null || !Continuous(previous, row)) starts.Add(index);
                previous = missing[index] ? null : row;
                // DriftEngine consumes signed int bins. BlockCopy is exact only
                // after checking the unsigned range for every input spectrum.
                for (int i = 0; i < row.Counts.Length; i++)
                    if (row.Counts[i] > int.MaxValue)
                        throw new DriftArchiveException("Overflow", index.ToString(CultureInfo.InvariantCulture));
                index++;
            }
            if (index != count) throw new DriftArchiveException("Changed");
            progress.Update("Scan", count, count);
            starts.Add(count);
            var windows = new List<DriftWindow>();
            var physical = new double[axis.Length - 2];
            Array.Copy(axis, 1, physical, 0, physical.Length);
            int sections = 0;
            using (var cursor = new Cursor(file, progress))
            {
                for (int j = 0; j + 1 < starts.Count; j++)
                {
                    int first = starts[j], length = starts[j + 1] - first;
                    progress.Update("Analyze", first, count);
                    if (missing[first])
                    {
                        windows.Add(new DriftWindow { First = first, Last = first,
                            Seconds = duration[first], Status = "MissingData" });
                        continue;
                    }
                    sections++;
                    var seconds = new double[length];
                    Array.Copy(duration, first, seconds, 0, length);
                    windows.AddRange(DriftEngine.Analyze(physical, first, seconds, cursor.Read, options, progress.Token));
                }
            }
            progress.Update("Analyze", count, count);
            var plan = new double[count];
            int next = 0;
            long corrected = 0;
            foreach (var window in windows)
            {
                if (window.First != next || window.Last < next || window.Last >= count)
                    throw new DriftArchiveException("InvalidData", "Window coverage.");
                double factor = window.Status == "Applied" ? window.Factor : 1;
                if (!(factor > 0) || double.IsInfinity(factor)) throw new DriftArchiveException("InvalidData");
                if (factor != 1) corrected += window.Last - window.First + 1;
                while (next <= window.Last) plan[next++] = factor;
            }
            if (next != count) throw new DriftArchiveException("InvalidData", "Incomplete window coverage.");
            var before = new long[axis.Length];
            var after = new long[axis.Length];
            var map = new Remap(axis);
            foreach (var row in Rows(file))
            {
                int i = (int)row.Index;
                progress.Update("Preview", i, count);
                uint[] output = map.Apply(row.Counts, plan[i]);
                if (row.DurationUs == 0) continue;
                for (int k = 0; k < axis.Length; k++)
                {
                    before[k] = checked(before[k] + row.Counts[k]);
                    after[k] = checked(after[k] + output[k]);
                }
            }
            progress.Update("Preview", count, count);
            return new DriftResult(path, hash, axis, windows, sections, before, after, plan, map.Outside, corrected);
        }

        static IEnumerable<ArchiveRow> Rows(ArchiveReader file) =>
            file.ReadSliceCore(0, file.RowCount, new uint[file.Channels]);

        // Piecewise linear inverse through the calibrated channel centres.
        // Keep both end bins unchanged. For every source bin the carried
        // fractional remainder keeps cumulative rounding error within half
        // a count over a run of consecutive corrected rows.
        sealed class Remap
        {
            readonly double[] axis, fraction, remainder;
            readonly int[] target;
            readonly uint[] output;
            double factor = 1;
            internal long Outside { get; private set; }

            internal Remap(double[] energy)
            {
                axis = energy;
                target = new int[axis.Length];
                fraction = new double[axis.Length];
                remainder = new double[axis.Length];
                output = new uint[axis.Length];
            }

            void Prepare(double scale)
            {
                int left = 1, end = axis.Length - 2;
                for (int i = 1; i <= end; i++)
                {
                    if (factor == 1) remainder[i] = 0.5;
                    double e = axis[i] * scale;
                    if (e < axis[1] || e > axis[end])
                    {
                        target[i] = 0;
                        continue;
                    }
                    while (left < end && axis[left + 1] <= e) left++;
                    target[i] = left;
                    fraction[i] = left == end ? 0 : (e - axis[left]) / (axis[left + 1] - axis[left]);
                }
                factor = scale;
            }

            internal uint[] Apply(uint[] input, double scale)
            {
                if (scale == 1)
                {
                    factor = 1;
                    return input;
                }
                if (scale != factor) Prepare(scale);
                Array.Clear(output, 0, output.Length);
                int last = input.Length - 1;
                output[0] = input[0];
                output[last] = input[last];
                checked
                {
                    for (int i = 1; i < last; i++)
                    {
                        uint n = input[i];
                        if (n == 0) continue;
                        int left = target[i];
                        if (left == 0)
                        {
                            Outside += n;
                            output[i] += n;
                            continue;
                        }
                        // Round cumulative flow across this target boundary.
                        // Different source channels can share a boundary, and a
                        // change of gain can send one source to a different pair.
                        double exact = n * fraction[i] + remainder[left];
                        uint right = (uint)exact;
                        remainder[left] = exact - right;
                        output[left] += n - right;
                        if (right != 0) output[left + 1] += right;
                    }
                }
                return output;
            }
        }

        static bool Equal<T>(T[] x, T[] y) =>
            x == null ? y == null : y != null && x.SequenceEqual(y);

        static bool SameMetadata(ArchiveReader source, ArchiveReader copy)
        {
            if (source.Mask != 31) return copy.Mask != 31 && source.MetadataJson == copy.MetadataJson;
            if (copy.Mask != 31 || copy.Minor != source.Minor) return false;
            // Both readers already enforce 32 lowercase hexadecimal digits.
            // Compare decoded IDs even if the original used JSON escapes.
            string id = (string)copy.Metadata["record_id"];
            if (id == (string)source.Metadata["record_id"]) return false;
            // Reproduce CreateLike's exact header transformation. RawMembers
            // keeps nested data and arbitrary-precision numeric literals intact.
            var fields = Aswf.Json.RawMembers(source.MetadataJson);
            fields["record_id"] = "\"record_id\":\"" + id + "\"";
            return copy.MetadataJson == "{" + string.Join(",", fields.Values) + "}";
        }

        static void Verify(ArchiveReader source, ArchiveReader copy, DriftResult result, Progress progress)
        {
            var axis = Axis(copy);
            if (source.Major != copy.Major || source.RowCount != copy.RowCount ||
                !SameMetadata(source, copy) || source.Channels != copy.Channels ||
                !Equal(source.Baseline, copy.Baseline) || !Equal(source.BaselineF64, copy.BaselineF64))
                throw new DriftArchiveException("Verification", "Header.");
            var map = new Remap(axis);
            using (var original = Rows(source).GetEnumerator())
            {
                int index = 0;
                foreach (var row in StrictRows(copy))
                {
                    progress.Update("Verify", index, result.Rows);
                    if (!original.MoveNext()) throw new DriftArchiveException("Verification");
                    var old = original.Current;
                    uint[] expected = map.Apply(old.Counts, result.Factor(index));
                    if (row.Index != old.Index || row.Grid != old.Grid || row.Session != old.Session ||
                        row.Sequence != old.Sequence || row.EndTicks != old.EndTicks ||
                        row.DurationUs != old.DurationUs || !Equal(row.Calibration, old.Calibration) ||
                        row.Fields.Count != old.Fields.Count || row.Counts.Length != expected.Length)
                        throw new DriftArchiveException("Verification", index.ToString(CultureInfo.InvariantCulture));
                    foreach (var pair in old.Fields)
                        if (!row.Fields.TryGetValue(pair.Key, out var value) || !Equal(pair.Value, value))
                            throw new DriftArchiveException("Verification", index.ToString(CultureInfo.InvariantCulture));
                    long difference = 0;
                    for (int k = 0; k < expected.Length; k++)
                    {
                        if (expected[k] != row.Counts[k])
                            throw new DriftArchiveException("Verification", index.ToString(CultureInfo.InvariantCulture));
                        difference += (long)old.Counts[k] - row.Counts[k];
                    }
                    if (difference != 0) throw new DriftArchiveException("Verification", "Row total.");
                    index++;
                }
                if (index != result.Rows || original.MoveNext() || map.Outside != result.Outside)
                    throw new DriftArchiveException("Verification");
                progress.Update("Verify", index, result.Rows);
            }
        }

        internal static void SaveCopy(DriftResult result, string destination, Action<string, int> progress,
            CancellationToken token)
        {
            string temporary = null;
            try
            {
                token.ThrowIfCancellationRequested();
                if (result == null || !result.CanSave) throw new DriftArchiveException("NoCorrection");
                destination = LocalPath(destination);
                if (File.Exists(destination) || Directory.Exists(destination) ||
                    string.Equals(result.Path, destination, StringComparison.OrdinalIgnoreCase))
                    throw new DriftArchiveException("Exists", destination);
                var reporter = new Progress(progress, token);
                using (var stream = LockSource(result.Path))
                {
                    if (!result.Matches(Hash(stream, reporter))) throw new DriftArchiveException("Changed");
                    using (var source = Open(stream, reporter))
                    {
                        var map = new Remap(Axis(source));
                        reporter.Update("Write", 0, result.Rows);
                        temporary = Path.Combine(Path.GetDirectoryName(destination),
                            ".drift-" + Guid.NewGuid().ToString("N") + ".partial");
                        // CreateLike uses FileMode.CreateNew. Complete closes the
                        // writer before a fresh, strict read of the whole copy.
                        using (var writer = Aswf.AswfWriter.CreateLike(temporary, source))
                        {
                            foreach (var row in Rows(source))
                            {
                                int i = (int)row.Index;
                                reporter.Update("Write", i, result.Rows);
                                row.Counts = map.Apply(row.Counts, result.Factor(i));
                                writer.Write(row);
                            }
                            token.ThrowIfCancellationRequested();
                            writer.Complete();
                        }
                        reporter.Update("Write", result.Rows, result.Rows);
                        using (var check = LockSource(temporary))
                        using (var copy = Open(check, reporter))
                            Verify(source, copy, result, reporter);
                        token.ThrowIfCancellationRequested();
                        // Same directory, no overwrite even if another process
                        // created the destination while verification was running.
                        try { File.Move(temporary, destination); }
                        catch (IOException ex) when (File.Exists(destination) || Directory.Exists(destination))
                        {
                            throw new DriftArchiveException("Exists", destination, ex);
                        }
                    }
                }
            }
            catch (OperationCanceledException) when (temporary == null) { throw; }
            catch (Exception ex) { throw Failure(ex, temporary); }
        }

        static DriftArchiveException Failure(Exception ex, string temporary)
        {
            string code = (ex as DriftArchiveException)?.Code ??
                (ex is OperationCanceledException ? "Cancelled" :
                ex is OverflowException ? "Overflow" :
                ex is IOException || ex is UnauthorizedAccessException ? "IO" : "InvalidData");
            if (temporary != null)
            {
                try { File.GetAttributes(temporary); }
                catch (FileNotFoundException) { temporary = null; }
                catch (DirectoryNotFoundException) { temporary = null; }
                catch (Exception check) when (check is IOException || check is UnauthorizedAccessException ||
                    check is System.Security.SecurityException)
                {
                    // Existence could not be established. The message explicitly
                    // identifies this as a possible path only.
                }
            }
            return new DriftArchiveException(code, ex.Message, ex, temporary);
        }
    }
}
