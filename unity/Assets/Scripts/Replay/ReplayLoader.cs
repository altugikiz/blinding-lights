// Reads the shared network/ folder and one per-replay folder according to replay/CONTRACT.md v1.0.
// Columns are looked up by header name (never by position), numbers are parsed with the
// invariant culture, and manifest.files[] sha256 values are checked before the data is used.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Security.Cryptography;
using System.Text;
using UnityEngine;

namespace BlindingLights.Replay
{
    public static class ReplayLoader
    {
        public const string SupportedContractVersion = "1.0";

        // ------------------------------------------------------------------ network/

        public static NetworkData LoadNetwork(string networkFolder)
        {
            var net = new NetworkData { FolderPath = networkFolder };

            // network.json
            var root = MiniJson.Obj(MiniJson.Parse(ReadText(Path.Combine(networkFolder, "network.json"))), "network.json");
            net.ContractVersion = MiniJson.Str(MiniJson.Get(root, "contract_version"), "contract_version");
            WarnIfUnsupported(net.ContractVersion, "network.json");
            net.NetSha256 = MiniJson.Str(MiniJson.Get(root, "net_sha256"), "net_sha256");

            var cs = MiniJson.Obj(MiniJson.Get(root, "coordinate_system"), "coordinate_system");
            net.Origin = ReadXY(MiniJson.Get(cs, "origin"), "coordinate_system.origin");

            var tram = new HashSet<string>(StringComparer.Ordinal);
            foreach (object o in MiniJson.Arr(MiniJson.Get(root, "tram_tracks"), "tram_tracks"))
                tram.Add(MiniJson.Str(o, "tram_tracks[]"));

            foreach (object o in MiniJson.Arr(MiniJson.Get(root, "lanes"), "lanes"))
            {
                var l = MiniJson.Obj(o, "lanes[]");
                var lane = new LaneInfo
                {
                    Id = MiniJson.Str(MiniJson.Get(l, "id"), "lanes[].id"),
                    EdgeId = MiniJson.Str(MiniJson.Get(l, "edge_id"), "lanes[].edge_id"),
                    Index = (int)MiniJson.Num(MiniJson.Get(l, "index"), "lanes[].index"),
                    SpeedLimitMs = (float)MiniJson.Num(MiniJson.Get(l, "speed_limit_ms"), "lanes[].speed_limit_ms"),
                    WidthM = (float)MiniJson.Num(MiniJson.Get(l, "width_m"), "lanes[].width_m"),
                    LengthM = (float)MiniJson.Num(MiniJson.Get(l, "length_m"), "lanes[].length_m"),
                    Shape = ReadPolyline(MiniJson.Get(l, "shape"), "lanes[].shape"),
                    IsInternal = MiniJson.Bool(MiniJson.Get(l, "is_internal"), "lanes[].is_internal"),
                };
                var allow = MiniJson.Arr(MiniJson.Get(l, "allow"), "lanes[].allow");
                lane.Allow = new string[allow.Count];
                for (int i = 0; i < allow.Count; i++) lane.Allow[i] = MiniJson.Str(allow[i], "lanes[].allow[]");
                lane.IsTramTrack = tram.Contains(lane.Id);
                SumoCoordinates.PrepareLane(lane);
                net.Lanes[lane.Id] = lane;
            }

            ReplayKinematics.BuildSuccessors(net);

            foreach (object o in MiniJson.Arr(MiniJson.Get(root, "junctions"), "junctions"))
            {
                var j = MiniJson.Obj(o, "junctions[]");
                net.Junctions.Add(new JunctionInfo
                {
                    Id = MiniJson.Str(MiniJson.Get(j, "id"), "junctions[].id"),
                    Type = MiniJson.Str(MiniJson.Get(j, "type"), "junctions[].type"),
                    Center = new Vector2((float)MiniJson.Num(MiniJson.Get(j, "x"), "junctions[].x"),
                                         (float)MiniJson.Num(MiniJson.Get(j, "y"), "junctions[].y")),
                    Shape = ReadPolyline(MiniJson.Get(j, "shape"), "junctions[].shape"),
                });
            }

            foreach (object o in MiniJson.Arr(MiniJson.Get(root, "stop_lines"), "stop_lines"))
            {
                var s = MiniJson.Obj(o, "stop_lines[]");
                net.StopLines.Add(new KeyValuePair<string, Vector2>(
                    MiniJson.Str(MiniJson.Get(s, "lane_id"), "stop_lines[].lane_id"),
                    new Vector2((float)MiniJson.Num(MiniJson.Get(s, "x"), "stop_lines[].x"),
                                (float)MiniJson.Num(MiniJson.Get(s, "y"), "stop_lines[].y"))));
            }

            // tls_links.json
            var tls = MiniJson.Obj(MiniJson.Parse(ReadText(Path.Combine(networkFolder, "tls_links.json"))), "tls_links.json");
            WarnIfUnsupported(MiniJson.Str(MiniJson.Get(tls, "contract_version"), "contract_version"), "tls_links.json");
            net.TlsId = MiniJson.Str(MiniJson.Get(tls, "tls_id"), "tls_id");
            net.StateStringLength = (int)MiniJson.Num(MiniJson.Get(tls, "state_string_length"), "state_string_length");
            int nLinks = (int)MiniJson.Num(MiniJson.Get(tls, "n_links"), "n_links");
            if (nLinks != net.StateStringLength)
                Debug.LogError($"[Replay] tls_links.json: n_links ({nLinks}) != state_string_length ({net.StateStringLength}); contract requires equality.");
            foreach (object o in MiniJson.Arr(MiniJson.Get(tls, "links"), "links"))
            {
                var k = MiniJson.Obj(o, "links[]");
                net.Links.Add(new TlsLink
                {
                    Index = (int)MiniJson.Num(MiniJson.Get(k, "index"), "links[].index"),
                    IncomingLane = MiniJson.Str(MiniJson.Get(k, "incoming_lane"), "links[].incoming_lane"),
                    OutgoingLane = MiniJson.Str(MiniJson.Get(k, "outgoing_lane"), "links[].outgoing_lane"),
                    ViaLane = MiniJson.Str(MiniJson.Get(k, "via_lane"), "links[].via_lane"),
                    Direction = MiniJson.Str(MiniJson.Get(k, "direction"), "links[].direction"),
                    StopLine = ReadXY(MiniJson.Get(k, "stop_line"), "links[].stop_line"),
                });
            }

            // phases.json (only the green phase names are needed for the UI)
            string phasesPath = Path.Combine(networkFolder, "phases.json");
            if (File.Exists(phasesPath))
            {
                var ph = MiniJson.Obj(MiniJson.Parse(ReadText(phasesPath)), "phases.json");
                var greens = MiniJson.Obj(MiniJson.Get(ph, "green_phases"), "green_phases");
                foreach (var kv in greens)
                {
                    var g = MiniJson.Obj(kv.Value, "green_phases." + kv.Key);
                    net.GreenPhaseNames[kv.Key] = MiniJson.Str(MiniJson.Get(g, "name"), "green_phases.name");
                }
            }

            return net;
        }

        // ------------------------------------------------------------------ one replay folder

        public static ReplayData LoadReplay(string replayFolder)
        {
            var data = new ReplayData { FolderPath = replayFolder };

            // manifest.json
            var m = MiniJson.Obj(MiniJson.Parse(ReadText(Path.Combine(replayFolder, "manifest.json"))), "manifest.json");
            data.ContractVersion = MiniJson.Str(MiniJson.Get(m, "contract_version"), "contract_version");
            WarnIfUnsupported(data.ContractVersion, "manifest.json");
            data.Scenario = MiniJson.Str(MiniJson.Get(m, "scenario"), "scenario");
            data.ControllerName = MiniJson.Str(MiniJson.Get(MiniJson.Obj(MiniJson.Get(m, "controller"), "controller"), "name"), "controller.name");
            data.Seed = (long)MiniJson.Num(MiniJson.Get(m, "seed"), "seed");
            data.Density = MiniJson.Str(MiniJson.Get(m, "density"), "density");
            data.AmbulanceEnabled = MiniJson.Bool(MiniJson.Get(MiniJson.Obj(MiniJson.Get(m, "ambulance"), "ambulance"), "enabled"), "ambulance.enabled");
            data.StepLengthS = (float)MiniJson.Num(MiniJson.Get(m, "step_length_s"), "step_length_s");
            if (Math.Abs(data.StepLengthS - 1f) > 1e-6f)
                Debug.LogWarning($"[Replay] step_length_s = {data.StepLengthS}; this player assumes one row per 1 s (contract v1.0).");

            var range = MiniJson.Arr(MiniJson.Get(m, "time_range_s"), "time_range_s");
            data.T0 = (int)MiniJson.Num(range[0], "time_range_s[0]");
            data.T1 = (int)MiniJson.Num(range[1], "time_range_s[1]");
            var cs = MiniJson.Obj(MiniJson.Get(m, "coordinate_system"), "coordinate_system");
            data.Origin = ReadXY(MiniJson.Get(cs, "origin"), "coordinate_system.origin");

            CheckIntegrity(data, MiniJson.Arr(MiniJson.Get(m, "files"), "files"));

            LoadVehicles(data, Path.Combine(replayFolder, "vehicles.csv.gz"));
            LoadSignals(data, Path.Combine(replayFolder, "signals.csv.gz"));
            string eventsPath = Path.Combine(replayFolder, "events.csv");
            if (File.Exists(eventsPath)) LoadEvents(data, eventsPath);

            return data;
        }

        /// <summary>Lists sub-folders of <paramref name="demoRoot"/> that contain a manifest.json.</summary>
        public static List<string> FindReplayFolders(string demoRoot)
        {
            var result = new List<string>();
            if (!Directory.Exists(demoRoot)) return result;
            foreach (string dir in Directory.GetDirectories(demoRoot))
                if (File.Exists(Path.Combine(dir, "manifest.json"))) result.Add(dir);
            result.Sort(StringComparer.Ordinal);
            return result;
        }

        // ------------------------------------------------------------------ CSV readers

        private static void LoadVehicles(ReplayData data, string path)
        {
            // The manifest time range is authoritative; widen it if rows fall outside (logged).
            var rows = new List<KeyValuePair<int, VehicleSample>>();
            int minT = data.T0, maxT = data.T1;
            ReadCsv(path, true, (col, f) =>
            {
                int t = ParseInt(f[col["t"]]);
                var s = new VehicleSample
                {
                    Id = f[col["id"]],
                    Kind = ParseKind(f[col["type"]]),
                    LengthM = ParseFloat(f[col["length_m"]]),
                    WidthM = ParseFloat(f[col["width_m"]]),
                    Position = new Vector2(ParseFloat(f[col["x"]]), ParseFloat(f[col["y"]])),
                    AngleDeg = ParseFloat(f[col["angle_deg"]]),
                    SpeedMs = ParseFloat(f[col["speed_ms"]]),
                    LaneId = f[col["lane_id"]],
                    LanePosM = ParseFloat(f[col["lane_pos_m"]]),
                    EdgeId = f[col["edge_id"]],
                    Signals = ParseInt(f[col["signals"]]),
                };
                if (t < minT) minT = t;
                if (t > maxT) maxT = t;
                rows.Add(new KeyValuePair<int, VehicleSample>(t, s));
            }, new[] { "t", "id", "type", "length_m", "width_m", "x", "y", "angle_deg", "speed_ms", "lane_id", "lane_pos_m", "edge_id", "signals" });

            if (minT != data.T0 || maxT != data.T1)
            {
                Debug.LogWarning($"[Replay] vehicles.csv.gz spans t={minT}..{maxT}, outside manifest time_range_s {data.T0}..{data.T1}; using the wider range.");
                data.T0 = Math.Min(data.T0, minT);
                data.T1 = Math.Max(data.T1, maxT);
            }

            int n = data.FrameCount;
            var lists = new List<VehicleSample>[n];
            foreach (var kv in rows)
            {
                int k = kv.Key - data.T0;
                (lists[k] ??= new List<VehicleSample>()).Add(kv.Value);
            }
            data.Frames = new VehicleSample[n][];
            data.FrameIndex = new Dictionary<string, int>[n];
            for (int k = 0; k < n; k++)
            {
                var arr = lists[k] != null ? lists[k].ToArray() : Array.Empty<VehicleSample>();
                var idx = new Dictionary<string, int>(arr.Length, StringComparer.Ordinal);
                for (int i = 0; i < arr.Length; i++) idx[arr[i].Id] = i;
                data.Frames[k] = arr;
                data.FrameIndex[k] = idx;
            }
        }

        private static void LoadSignals(ReplayData data, string path)
        {
            data.Signals = new SignalSample[data.FrameCount];
            ReadCsv(path, true, (col, f) =>
            {
                int k = ParseInt(f[col["t"]]) - data.T0;
                if (k < 0 || k >= data.Signals.Length) return; // outside the vehicle/manifest range
                data.Signals[k] = new SignalSample
                {
                    Present = true,
                    State = f[col["state"]],
                    Phase = f[col["phase"]],
                    SecondsInState = ParseInt(f[col["seconds_in_state"]]),
                };
            }, new[] { "t", "state", "phase", "seconds_in_state" });
        }

        private static void LoadEvents(ReplayData data, string path)
        {
            ReadCsv(path, false, (col, f) =>
            {
                data.Events.Add(new ReplayEvent
                {
                    T = ParseInt(f[col["t"]]),
                    Type = f[col["type"]],
                    Ids = f[col["ids"]],
                    Details = f[col["details"]],
                });
            }, new[] { "t", "type", "ids", "details" });
            data.Events.Sort((a, b) => a.T.CompareTo(b.T));
        }

        private static void ReadCsv(string path, bool gzip, Action<Dictionary<string, int>, List<string>> onRow, string[] requiredColumns)
        {
            using (Stream file = File.OpenRead(path))
            using (Stream s = gzip ? new GZipStream(file, CompressionMode.Decompress) : file)
            using (var reader = new StreamReader(s, Encoding.UTF8))
            {
                string header = reader.ReadLine() ?? throw new FormatException($"{path}: empty file.");
                var names = SplitCsvLine(header);
                var col = new Dictionary<string, int>(StringComparer.Ordinal);
                for (int i = 0; i < names.Count; i++) col[names[i].Trim()] = i;
                foreach (string req in requiredColumns)
                    if (!col.ContainsKey(req)) throw new FormatException($"{Path.GetFileName(path)}: missing column '{req}'.");

                string line;
                int lineNo = 1;
                while ((line = reader.ReadLine()) != null)
                {
                    lineNo++;
                    if (line.Length == 0) continue;
                    var fields = SplitCsvLine(line);
                    if (fields.Count < names.Count)
                        throw new FormatException($"{Path.GetFileName(path)} line {lineNo}: {fields.Count} fields, header has {names.Count}.");
                    onRow(col, fields);
                }
            }
        }

        /// <summary>RFC-4180 style split: handles quoted fields containing commas or doubled quotes.</summary>
        private static List<string> SplitCsvLine(string line)
        {
            var fields = new List<string>();
            var sb = new StringBuilder();
            bool quoted = false;
            for (int i = 0; i < line.Length; i++)
            {
                char c = line[i];
                if (quoted)
                {
                    if (c == '"')
                    {
                        if (i + 1 < line.Length && line[i + 1] == '"') { sb.Append('"'); i++; }
                        else quoted = false;
                    }
                    else sb.Append(c);
                }
                else if (c == '"') quoted = true;
                else if (c == ',') { fields.Add(sb.ToString()); sb.Length = 0; }
                else if (c != '\r') sb.Append(c);
            }
            fields.Add(sb.ToString());
            return fields;
        }

        // ------------------------------------------------------------------ integrity (manifest.files[])

        private static void CheckIntegrity(ReplayData data, List<object> files)
        {
            data.IntegrityChecked = true;
            data.IntegrityOk = true;
            foreach (object o in files)
            {
                var f = MiniJson.Obj(o, "files[]");
                string name = MiniJson.Str(MiniJson.Get(f, "name"), "files[].name");
                string expected = MiniJson.Str(MiniJson.Get(f, "sha256"), "files[].sha256").ToLowerInvariant();
                string path = Path.Combine(data.FolderPath, name);
                if (!File.Exists(path))
                {
                    Fail(data, $"{name}: listed in manifest but missing");
                    continue;
                }
                byte[] bytes = File.ReadAllBytes(path);
                if (Sha256Hex(bytes) == expected) continue;

                // A Windows checkout with core.autocrlf=true rewrites LF as CRLF in text files, which
                // changes the hash although the content is the same. Retry with CRLF → LF; report it.
                if (!name.EndsWith(".gz", StringComparison.Ordinal) && Sha256Hex(StripCarriageReturns(bytes)) == expected)
                {
                    Debug.LogWarning($"[Replay] {name}: sha256 matches only after CRLF→LF normalisation (git line-ending conversion on checkout).");
                    continue;
                }
                Fail(data, $"{name}: sha256 mismatch");
            }
        }

        private static void Fail(ReplayData data, string problem)
        {
            data.IntegrityOk = false;
            data.IntegrityProblems.Add(problem);
            Debug.LogError($"[Replay] {data.FolderPath}: {problem}. Contract: a replay with a sha256 mismatch is INVALID.");
        }

        private static byte[] StripCarriageReturns(byte[] bytes)
        {
            var output = new List<byte>(bytes.Length);
            for (int i = 0; i < bytes.Length; i++)
                if (!(bytes[i] == (byte)'\r' && i + 1 < bytes.Length && bytes[i + 1] == (byte)'\n')) output.Add(bytes[i]);
            return output.ToArray();
        }

        private static string Sha256Hex(byte[] bytes)
        {
            using (var sha = SHA256.Create())
            {
                byte[] hash = sha.ComputeHash(bytes);
                var sb = new StringBuilder(hash.Length * 2);
                foreach (byte b in hash) sb.Append(b.ToString("x2", CultureInfo.InvariantCulture));
                return sb.ToString();
            }
        }

        // ------------------------------------------------------------------ small helpers

        private static string ReadText(string path) => File.ReadAllText(path, Encoding.UTF8);

        private static void WarnIfUnsupported(string version, string file)
        {
            if (!string.Equals(version, SupportedContractVersion, StringComparison.Ordinal))
                Debug.LogWarning($"[Replay] {file}: contract_version '{version}', this player was written for '{SupportedContractVersion}'.");
        }

        private static Vector2 ReadXY(object o, string what)
        {
            var a = MiniJson.Arr(o, what);
            if (a.Count < 2) throw new FormatException($"'{what}' needs two numbers.");
            return new Vector2((float)MiniJson.Num(a[0], what), (float)MiniJson.Num(a[1], what));
        }

        private static Vector2[] ReadPolyline(object o, string what)
        {
            var a = MiniJson.Arr(o, what);
            var pts = new Vector2[a.Count];
            for (int i = 0; i < a.Count; i++) pts[i] = ReadXY(a[i], what);
            return pts;
        }

        private static VehicleKind ParseKind(string s)
        {
            switch (s)
            {
                case "passenger": return VehicleKind.Passenger;
                case "tram": return VehicleKind.Tram;
                case "emergency": return VehicleKind.Emergency;
                default: return VehicleKind.Unknown;
            }
        }

        private static float ParseFloat(string s) => float.Parse(s, NumberStyles.Float, CultureInfo.InvariantCulture);

        private static int ParseInt(string s) => int.Parse(s, NumberStyles.Integer, CultureInfo.InvariantCulture);
    }
}
