// Checks that the player shows the recorded replays correctly: signal heads, junction entries,
// turning paths, box headings and box positions. Every test runs on every replay folder found
// under ../replay/demo (read-only). Run: Window → General → Test Runner → EditMode, or
//   Unity.exe -batchmode -projectPath unity -runTests -testPlatform EditMode -testResults results.xml
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using NUnit.Framework;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace BlindingLights.Replay.Tests
{
    public class ReplayPlaybackTests
    {
        private const string NetworkFolder = "../replay/network";
        private const string DemoRoot = "../replay/demo";

        private static NetworkData _network;
        private static readonly Dictionary<string, ReplayData> Cache = new Dictionary<string, ReplayData>();

        private static NetworkData Network => _network ??= ReplayLoader.LoadNetwork(ReplayPlayer.ResolvePath(NetworkFolder));

        public static IEnumerable<string> Demos() =>
            ReplayLoader.FindReplayFolders(ReplayPlayer.ResolvePath(DemoRoot)).Select(Path.GetFileName);

        private static ReplayData Load(string demo)
        {
            if (!Cache.TryGetValue(demo, out var data))
                Cache[demo] = data = ReplayLoader.LoadReplay(Path.Combine(ReplayPlayer.ResolvePath(DemoRoot), demo));
            return data;
        }

        private static void Report(string text)
        {
            TestContext.WriteLine(text);
            Debug.Log("[ReplayTest] " + text);
        }

        private static float Percentile(List<float> values, float p)
        {
            if (values.Count == 0) return 0f;
            values.Sort();
            return values[Mathf.Clamp((int)(p * (values.Count - 1)), 0, values.Count - 1)];
        }

        // ------------------------------------------------------------------ data sanity

        [Test]
        public void DemoFolderIsNotEmpty()
        {
            Assert.That(Demos().Count(), Is.GreaterThan(0), "No replay folders found under " + DemoRoot);
        }

        [TestCaseSource(nameof(Demos))]
        public void ReplayIsIntactAndEveryVehicleLaneExists(string demo)
        {
            var data = Load(demo);
            Assert.That(data.IntegrityOk, Is.True, "manifest sha256: " + string.Join("; ", data.IntegrityProblems));

            int missing = 0, rows = 0;
            foreach (var frame in data.Frames)
                foreach (var v in frame)
                {
                    rows++;
                    if (!Network.Lanes.ContainsKey(v.LaneId)) missing++;
                }
            Report($"{demo}: {rows} vehicle rows, {missing} with an unknown lane");
            Assert.That(missing, Is.EqualTo(0));
            foreach (var s in data.Signals)
                if (s.Present) Assert.That(s.State.Length, Is.EqualTo(Network.StateStringLength));
        }

        // ------------------------------------------------------------------ signals

        /// <summary>
        /// A vehicle that moves from an incoming lane onto a link's junction lane (via_lane) must have that
        /// link's character G, g or y in the second before or the second of entry. A wrong link-index mapping
        /// would show up as vehicles "entering on red".
        /// </summary>
        [TestCaseSource(nameof(Demos))]
        public void VehiclesEnterTheJunctionOnlyOnTheirLinksGreenOrYellow(string demo)
        {
            var data = Load(demo);
            var linkByVia = Network.Links.ToDictionary(l => l.ViaLane, StringComparer.Ordinal);

            int entries = 0, onRed = 0, wrongIncoming = 0, laneChangeAtEntry = 0;
            var examples = new List<string>();
            for (int k = 1; k < data.FrameCount; k++)
            {
                var prevIndex = data.FrameIndex[k - 1];
                foreach (var v in data.Frames[k])
                {
                    if (!linkByVia.TryGetValue(v.LaneId, out var link)) continue;
                    if (!prevIndex.TryGetValue(v.Id, out int j)) continue;
                    string prevLane = data.Frames[k - 1][j].LaneId;
                    if (Network.Lanes[prevLane].IsInternal) continue; // already inside the junction

                    entries++;
                    if (prevLane != link.IncomingLane)
                    {
                        // Lane change onto the link's incoming lane and entry within the same second.
                        if (Network.Lanes[prevLane].EdgeId == Network.Lanes[link.IncomingLane].EdgeId) laneChangeAtEntry++;
                        else
                        {
                            wrongIncoming++;
                            if (examples.Count < 5) examples.Add($"{v.Id} t={k + data.T0} from {prevLane} into link {link.Index}");
                        }
                    }
                    char before = data.Signals[k - 1].Present ? data.Signals[k - 1].State[link.Index] : '?';
                    char now = data.Signals[k].Present ? data.Signals[k].State[link.Index] : '?';
                    if ("Ggy".IndexOf(before) < 0 && "Ggy".IndexOf(now) < 0)
                    {
                        onRed++;
                        if (examples.Count < 5) examples.Add($"{v.Id} t={k + data.T0} link {link.Index} ({before}->{now})");
                    }
                }
            }
            Report($"{demo}: {entries} junction entries, {onRed} on red, {laneChangeAtEntry} lane change at entry (same edge), " +
                   $"{wrongIncoming} from another edge");
            Assert.That(entries, Is.GreaterThan(0), "no junction entries found — the test would be vacuous");
            Assert.That(wrongIncoming, Is.EqualTo(0), "via_lane reached from another edge: " + string.Join(", ", examples));
            Assert.That(onRed, Is.EqualTo(0), "entries on red: " + string.Join(", ", examples));
        }

        /// <summary>
        /// ReplayScene contains a network baked from the current network.json (every lane, one head per link at
        /// its stop line), and during playback head i shows character i of the state string.
        /// </summary>
        [Test]
        public void SceneNetworkMatchesNetworkJsonAndHeadsShowTheirOwnLink()
        {
            const string scenePath = "Assets/Scenes/ReplayScene.unity";
            Assert.That(File.Exists(scenePath), Is.True, scenePath + " is missing (Blinding Lights → Build Replay Scene)");
            var scene = EditorSceneManager.OpenScene(scenePath, OpenSceneMode.Additive);
            ReplayPlayer player = null;
            try
            {
                foreach (var root in scene.GetRootGameObjects())
                    if (player == null) player = root.GetComponentInChildren<ReplayPlayer>(true);
                Assert.That(player, Is.Not.Null, "ReplayScene has no ReplayPlayer");
                var view = player.networkView;
                Assert.That(view, Is.Not.Null, "ReplayScene has no baked network view");
                Assert.That(view.Matches(Network, Network.Origin), Is.True,
                    "baked network is out of date (Blinding Lights → Rebuild Network In Scene)");

                int lines = view.GetComponentsInChildren<LineRenderer>(true).Length;
                Assert.That(lines, Is.EqualTo(Network.Lanes.Count + Network.Junctions.Count(j => j.Shape != null && j.Shape.Length >= 2)),
                    "one line per lane and per junction outline expected");

                foreach (var link in Network.Links)
                {
                    var head = view.signalHeads[link.Index];
                    Assert.That(head, Is.Not.Null, $"link {link.Index} has no head");
                    Vector3 stop = SumoCoordinates.ToUnity(link.StopLine, view.origin, ReplayVisuals.SignalHeadHeight);
                    // Heads of one stop line are spread across the lane: at most ~half of 5 heads × 1.76 m away.
                    Assert.That(Vector3.Distance(head.transform.position, stop), Is.LessThan(5f),
                        $"head of link {link.Index} is not at its stop line");
                }

                string demo = Demos().First();
                Assert.That(player.Load(Path.Combine(DemoRoot, demo)), Is.True, player.LastError);
                Assert.That(player.View, Is.SameAs(view), "the player built a temporary view instead of using the baked one");

                int checkedSeconds = 0;
                for (int t = player.Data.T0; t <= player.Data.T1; t += 7)
                {
                    player.SetTime(t);
                    var s = player.Data.Signals[t - player.Data.T0];
                    if (!s.Present) continue;
                    checkedSeconds++;
                    for (int i = 0; i < view.signalHeads.Length; i++)
                        Assert.That(ReplayVisuals.GetColor(view.signalHeads[i]), Is.EqualTo(ReplayVisuals.SignalColor(s.State[i])),
                            $"t={t}: head {i} colour does not match state '{s.State[i]}'");
                }
                Report($"{demo}: {lines} lines, {view.signalHeads.Length} heads, {checkedSeconds} seconds of signal colours checked");
                Assert.That(checkedSeconds, Is.GreaterThan(0));
            }
            finally
            {
                if (player != null) player.ClearGenerated();
                EditorSceneManager.CloseScene(scene, true);
            }
        }

        // ------------------------------------------------------------------ models

        /// <summary>
        /// The drawn vehicle models keep the replay's size: every model is length_m × width_m, stands on the road, is
        /// centred on the computed box, and a vehicle id always gets the same model.
        /// </summary>
        [Test]
        public void VehicleModelsHaveTheReplaySize()
        {
            var scene = EditorSceneManager.OpenScene("Assets/Scenes/ReplayScene.unity", OpenSceneMode.Additive);
            ReplayPlayer player = null;
            try
            {
                player = scene.GetRootGameObjects().Select(r => r.GetComponentInChildren<ReplayPlayer>(true)).First(p => p != null);
                Assert.That(player.models, Is.Not.Null, "no model set (Blinding Lights → Set Up Models)");
                string demo = Demos().First(d => d.StartsWith("ambulance_2x_on", StringComparison.Ordinal));
                Assert.That(player.Load(Path.Combine(DemoRoot, demo)), Is.True, player.LastError);

                var checkedPerKind = new Dictionary<VehicleKind, int>();
                var modelOf = new Dictionary<string, Mesh>();
                for (int t = player.Data.T0; t <= player.Data.T1; t += 20)
                {
                    player.SetTime(t);
                    foreach (var v in player.Data.Frames[t - player.Data.T0])
                    {
                        Transform tr = player.VehicleTransform(v.Id);
                        Assert.That(tr, Is.Not.Null, $"{v.Id} is not drawn at t={t}");
                        Mesh mesh = tr.GetComponent<MeshFilter>().sharedMesh;
                        Assert.That(Vector3.Distance(tr.lossyScale, Vector3.one), Is.LessThan(1e-4f), $"{v.Id} is scaled");
                        Assert.That(mesh.name, Does.Not.Contain("box"), $"{v.Kind} {v.Id} has no model");
                        Assert.That(mesh.bounds.size.z, Is.EqualTo(v.LengthM).Within(0.02f), $"{v.Id}: model length");
                        Assert.That(mesh.bounds.size.x, Is.EqualTo(v.WidthM).Within(0.02f), $"{v.Id}: model width");
                        Assert.That(mesh.bounds.min.y, Is.EqualTo(0f).Within(0.05f), $"{v.Id}: model is not on the ground");
                        Assert.That(new Vector2(mesh.bounds.center.x, mesh.bounds.center.z).magnitude, Is.LessThan(0.02f), $"{v.Id}: model is off-centre");
                        if (modelOf.TryGetValue(v.Id, out var before)) Assert.That(mesh, Is.SameAs(before), $"{v.Id} changed its model");
                        modelOf[v.Id] = mesh;
                        checkedPerKind[v.Kind] = checkedPerKind.TryGetValue(v.Kind, out int n) ? n + 1 : 1;
                    }
                }
                Report($"{demo}: model sizes checked: " + string.Join(", ", checkedPerKind.Select(kv => $"{kv.Key} {kv.Value}")) +
                       $"; {modelOf.Values.Distinct().Count()} different models");
                foreach (var kind in new[] { VehicleKind.Passenger, VehicleKind.Tram, VehicleKind.Emergency })
                    Assert.That(checkedPerKind.ContainsKey(kind), Is.True, $"no {kind} was checked");
                // Fixed value: the model choice must not change between runs or Unity versions.
                Assert.That(ReplayModelSet.StableHash("g47_0"), Is.EqualTo(3181962790u));
            }
            finally
            {
                if (player != null) player.ClearGenerated();
                EditorSceneManager.CloseScene(scene, true);
            }
        }

        /// <summary>Every signal state is recognisable without colour: own ground mark shape; lamp on the red/yellow/green lens.</summary>
        [Test]
        public void SignalStatesAreReadableWithoutColour()
        {
            const string states = "rygG";
            var shapes = states.Select(ReplayVisuals.MarkMesh).ToList();
            Assert.That(shapes, Has.None.Null);
            Assert.That(shapes.Distinct().Count(), Is.EqualTo(states.Length), "two states share a ground mark");
            Assert.That(states.Select(ReplayVisuals.SignalStateName).Distinct().Count(), Is.EqualTo(states.Length));

            float red = ReplayVisuals.LampPosition('r').y, yellow = ReplayVisuals.LampPosition('y').y, green = ReplayVisuals.LampPosition('G').y;
            Assert.That(red, Is.GreaterThan(yellow), "red must be the top lens");
            Assert.That(yellow, Is.GreaterThan(green), "green must be the bottom lens");
            Assert.That(ReplayVisuals.MarkMesh('?'), Is.Null, "no data must show no mark");
        }

        // ------------------------------------------------------------------ interface

        /// <summary>Every interface action has exactly one key, and no key is already used by the camera.</summary>
        [Test]
        public void EveryInterfaceActionHasItsOwnKey()
        {
            var cameraKeys = new[]
            {
                KeyCode.Tab, KeyCode.W, KeyCode.A, KeyCode.S, KeyCode.D, KeyCode.Alpha1, KeyCode.Alpha2, KeyCode.Alpha3, KeyCode.F,
                KeyCode.R, KeyCode.T, KeyCode.Escape, KeyCode.E, KeyCode.Q, KeyCode.LeftShift, KeyCode.RightShift,
                KeyCode.UpArrow, KeyCode.DownArrow, KeyCode.LeftArrow, KeyCode.RightArrow,
            };
            Assert.That(ReplayHud.Keys.Keys.Intersect(cameraKeys), Is.Empty);
            Assert.That(ReplayHud.Keys.Values, Is.EquivalentTo(Enum.GetValues(typeof(ReplayHud.HudAction))));
        }

        /// <summary>
        /// The signal panel lists 4 road approaches and 2 tram directions that cover all links once, and its names agree
        /// with the approach recorded in the ambulance events (the ambulance uses a lane of the approach with that name).
        /// </summary>
        [Test]
        public void SignalPanelApproachesMatchTheRecordedOnes()
        {
            var approaches = JunctionApproach.FromNetwork(Network);
            Assert.That(approaches.Count(x => !x.IsTram), Is.EqualTo(4));
            Assert.That(approaches.Count(x => x.IsTram), Is.EqualTo(2));
            Assert.That(approaches.Select(x => x.Name).Distinct().Count(), Is.EqualTo(6));
            Assert.That(approaches.SelectMany(x => x.Links.Values).SelectMany(x => x).OrderBy(i => i),
                Is.EqualTo(Enumerable.Range(0, Network.StateStringLength)));

            var seen = new HashSet<string>();
            foreach (string demo in Demos().Where(d => d.StartsWith("ambulance_", StringComparison.Ordinal)))
            {
                var data = Load(demo);
                foreach (var e in data.Events.Where(e => e.Type == "ambulance_insert"))
                {
                    string recorded = e.Details.Split('=')[1]; // "approach=baha_north"
                    var edges = new HashSet<string>(data.Frames.SelectMany(f => f).Where(v => v.Id == e.Ids).Select(v => v.EdgeId));
                    var used = approaches.Where(x => edges.Contains(x.EdgeId)).ToList();
                    Assert.That(used.Count, Is.EqualTo(1), $"{demo}: {e.Ids} uses {used.Count} approaches");
                    string[] parts = recorded.Split('_');
                    Assert.That(used[0].Street, Does.StartWith(parts[0]).IgnoreCase, demo);
                    Assert.That(used[0].Side, Is.EqualTo(parts[1]), demo);
                    seen.Add(recorded);
                }
            }
            Report("approach names checked against the ambulance events: " + string.Join(", ", seen.OrderBy(x => x)));
            Assert.That(seen.Count, Is.EqualTo(4));
        }

        /// <summary>Next / previous event visits every event once in order (also several in one second); steps stay in range.</summary>
        [Test]
        public void EventNavigationVisitsEveryEvent()
        {
            var go = new GameObject("player (test)");
            try
            {
                var player = go.AddComponent<ReplayPlayer>();
                string demo = Demos().First(d => d.StartsWith("ambulance_2x_on", StringComparison.Ordinal));
                Assert.That(player.Load(Path.Combine(DemoRoot, demo)), Is.True, player.LastError);
                int n = player.Data.Events.Count;
                int firstLater = player.Data.Events.FindIndex(e => e.T > player.Data.T0);
                for (int i = firstLater; i < n; i++)
                {
                    Assert.That(player.JumpToEvent(1), Is.EqualTo(i));
                    Assert.That(player.CurrentTime, Is.EqualTo(player.Data.Events[i].T));
                }
                Assert.That(player.JumpToEvent(1), Is.EqualTo(-1), "no event after the last one");
                for (int i = n - 2; i >= firstLater; i--) Assert.That(player.JumpToEvent(-1), Is.EqualTo(i));

                player.SetTime(player.Data.T1);
                player.StepBy(30);
                Assert.That(player.CurrentTime, Is.EqualTo(player.Data.T1));
                player.playbackSpeed = 5f;
                player.ChangeSpeed(1);
                Assert.That(player.playbackSpeed, Is.EqualTo(20f));
                player.ChangeSpeed(1); player.ChangeSpeed(1);
                Assert.That(player.playbackSpeed, Is.EqualTo(60f));
            }
            finally
            {
                go.GetComponent<ReplayPlayer>().ClearGenerated();
                UnityEngine.Object.DestroyImmediate(go);
            }
        }

        // ------------------------------------------------------------------ vehicles and turns

        /// <summary>
        /// Between two samples the drawn front point must (a) move without jumps and (b) stay on the lane
        /// centre-line whenever the lane path is used — also through the curved junction lanes (turns).
        /// </summary>
        [TestCaseSource(nameof(Demos))]
        public void InterpolatedPathIsContinuousAndStaysOnTheLane(string demo)
        {
            var data = Load(demo);
            const int steps = 10;
            var modeCount = new Dictionary<InterpolationMode, int>();
            float maxOffLane = 0f, maxStraightOffLane = 0f, worstJumpRatio = 0f;
            string worstJump = "";
            int turnPairs = 0;

            for (int k = 0; k + 1 < data.FrameCount; k++)
            {
                var next = data.FrameIndex[k + 1];
                foreach (var a in data.Frames[k])
                {
                    if (!next.TryGetValue(a.Id, out int j)) continue;
                    var b = data.Frames[k + 1][j];
                    var la = Network.Lanes[a.LaneId];
                    var lb = Network.Lanes[b.LaneId];
                    if (la.IsInternal || lb.IsInternal) turnPairs++;
                    LaneInfo[] pathLanes = ReplayKinematics.PathLanes(Network, a, b) ?? new[] { la, lb };

                    Vector2 prev = a.Position;
                    // Allowed per-substep movement: speed × 1.2 (lane geometry factors are 0.99–1.02) plus 0.3 m.
                    float bound = Mathf.Max(a.SpeedMs, b.SpeedMs) * 1.2f / steps + 0.3f;
                    // A lateral lane change is instantaneous in SUMO; the player spreads it over the second.
                    ReplayKinematics.InterpolateFront(Network, a, b, 0.5f, out var pairMode);
                    if (pairMode == InterpolationMode.StraightLine || pairMode == InterpolationMode.LaneChange)
                        bound += Vector2.Distance(a.Position, b.Position) / steps;
                    for (int s = 1; s <= steps; s++)
                    {
                        float alpha = (float)s / steps;
                        Vector2 p = b.Position; // alpha = 1 is the next recorded sample
                        if (s < steps)
                        {
                            p = ReplayKinematics.InterpolateFront(Network, a, b, alpha, out var mode);
                            modeCount[mode] = modeCount.TryGetValue(mode, out int c) ? c + 1 : 1;
                            float off = float.MaxValue;
                            foreach (var lane in pathLanes) off = Mathf.Min(off, SumoCoordinates.DistanceToLane(lane, p));
                            // Lateral moves (lane change / straight line) lie between two lanes by design.
                            if (mode == InterpolationMode.StraightLine || mode == InterpolationMode.LaneChange)
                                maxStraightOffLane = Mathf.Max(maxStraightOffLane, off);
                            else maxOffLane = Mathf.Max(maxOffLane, off);
                        }
                        float ratio = Vector2.Distance(prev, p) / bound;
                        if (ratio > worstJumpRatio)
                        {
                            worstJumpRatio = ratio;
                            worstJump = $"{a.Id} t={k + data.T0}+{alpha:0.0} {a.LaneId}->{b.LaneId} jump {Vector2.Distance(prev, p):0.00} m, bound {bound:0.00} m";
                        }
                        prev = p;
                    }
                }
            }

            string modes = string.Join(", ", modeCount.OrderBy(kv => kv.Key).Select(kv => $"{kv.Key} {kv.Value}"));
            Report($"{demo}: {turnPairs} sample pairs touch a junction lane; substeps by mode: {modes}");
            Report($"{demo}: max distance to lane centre-line: lane path {maxOffLane:0.000} m, lane change / straight line {maxStraightOffLane:0.000} m");
            Report($"{demo}: worst substep jump {worstJumpRatio:0.00}× bound — {worstJump}");
            Assert.That(turnPairs, Is.GreaterThan(0), "no turning vehicles — the test would be vacuous");
            Assert.That(maxOffLane, Is.LessThan(0.05f), "lane-path interpolation left the lane centre-line");
            // Lateral moves must stay within one lane width (3.2 m) of the lane centre-lines. Corner-cutting through a
            // skipped junction lane measured 5.3–7.7 m before the path search.
            Assert.That(maxStraightOffLane, Is.LessThan(3.2f), "a straight-line move cuts across the road (skipped lane not found)");
            Assert.That(worstJumpRatio, Is.LessThanOrEqualTo(1f), "position jump between substeps: " + worstJump);
        }

        /// <summary>The box points the way the vehicle moves (checked on moving vehicles, turns included).</summary>
        [TestCaseSource(nameof(Demos))]
        public void BoxHeadingFollowsTheDirectionOfMotion(string demo)
        {
            var data = Load(demo);
            var all = new List<float>();
            var turns = new List<float>();
            float worst = 0f;
            string worstCase = "";

            for (int k = 0; k + 1 < data.FrameCount; k++)
            {
                var next = data.FrameIndex[k + 1];
                foreach (var a in data.Frames[k])
                {
                    if (a.SpeedMs < 3f || !next.TryGetValue(a.Id, out int j)) continue;
                    var b = data.Frames[k + 1][j];
                    if (b.SpeedMs < 3f) continue;

                    Vector2 p0 = ReplayKinematics.InterpolateFront(Network, a, b, 0.45f, out var m0);
                    Vector2 p1 = ReplayKinematics.Interpolate(Network, a, b, 0.55f, out var m1, out float heading);
                    // Lateral moves (lane changes) are excluded: the box turns along the lane, not sideways.
                    if (m0 == InterpolationMode.StraightLine || m1 == InterpolationMode.StraightLine ||
                        m0 == InterpolationMode.LaneChange || m1 == InterpolationMode.LaneChange) continue;
                    Vector2 d = p1 - p0;
                    if (d.sqrMagnitude < 1e-4f) continue;

                    // Direction of motion just before alpha 0.55 vs the heading the player draws at 0.55.
                    float motion = Mathf.Atan2(d.x, d.y) * Mathf.Rad2Deg; // SUMO convention: 0 = north, clockwise
                    float diff = Mathf.Abs(Mathf.DeltaAngle(motion, heading));
                    all.Add(diff);
                    if (Network.Lanes[a.LaneId].IsInternal || Network.Lanes[b.LaneId].IsInternal) turns.Add(diff);
                    if (diff > worst) { worst = diff; worstCase = $"{a.Id} t={k + data.T0} {a.LaneId}->{b.LaneId}"; }
                }
            }
            float p99 = Percentile(all, 0.99f), turnP99 = Percentile(turns, 0.99f), turnMedian = Percentile(turns, 0.5f);
            Report($"{demo}: heading vs motion, n={all.Count}: median {Percentile(all, 0.5f):0.0}°, p99 {p99:0.0}°, max {worst:0.0}° ({worstCase})");
            Report($"{demo}: in junction lanes, n={turns.Count}: median {turnMedian:0.0}°, p99 {turnP99:0.0}°");
            Assert.That(all.Count, Is.GreaterThan(0));
            Assert.That(p99, Is.LessThan(10f), "box heading differs from the direction of motion");
            Assert.That(turnP99, Is.LessThan(10f), "box heading differs from the direction of motion in junction lanes");
        }

        /// <summary>
        /// Passenger boxes (front point moved back by half a length) must lie on the road: centre within half a
        /// lane width of the current lane or a lane that leads into it.
        /// </summary>
        [TestCaseSource(nameof(Demos))]
        public void PassengerBoxesStayOnTheRoad(string demo)
        {
            var data = Load(demo);
            var predecessors = new Dictionary<string, List<LaneInfo>>(StringComparer.Ordinal);
            foreach (var l in Network.Lanes.Values)
            {
                var list = new List<LaneInfo>();
                foreach (var p in Network.Lanes.Values)
                    if (p != l && Vector2.Distance(SumoCoordinates.LaneEnd(p), SumoCoordinates.LaneStart(l)) <= ReplayKinematics.LaneContactTolerance)
                        list.Add(p);
                predecessors[l.Id] = list;
            }

            var offsets = new List<float>();
            int outside = 0;
            float worst = 0f;
            string worstCase = "";
            for (int k = 0; k < data.FrameCount; k++)
            {
                foreach (var v in data.Frames[k])
                {
                    if (v.Kind != VehicleKind.Passenger) continue;
                    var lane = Network.Lanes[v.LaneId];
                    ReplayKinematics.Interpolate(Network, v, null, 0f, out _, out float heading);
                    Vector2 centre = ReplayKinematics.BoxCentre(v.Position, heading, v.LengthM, true);
                    float off = SumoCoordinates.DistanceToLane(lane, centre);
                    foreach (var p in predecessors[lane.Id]) off = Mathf.Min(off, SumoCoordinates.DistanceToLane(p, centre));
                    offsets.Add(off);
                    if (off > lane.WidthM * 0.5f) outside++;
                    if (off > worst) { worst = off; worstCase = $"{v.Id} t={k + data.T0} {v.LaneId}"; }
                }
            }
            float p99 = Percentile(offsets, 0.99f);
            Report($"{demo}: passenger box centre to lane centre-line, n={offsets.Count}: median {Percentile(offsets, 0.5f):0.000} m, " +
                   $"p99 {p99:0.000} m, max {worst:0.000} m ({worstCase}); {outside} outside half a lane width");
            Assert.That(offsets.Count, Is.GreaterThan(0));
            Assert.That(p99, Is.LessThan(0.8f), "passenger boxes are drawn off the lane");
        }

        /// <summary>
        /// Every phase value recorded in a demo has its own time-line colour (not the no-data grey) and a named
        /// signal-panel label (not the "Phase x" fallback); this covers the 0/1/2 plan and the real-plan P1-P4/PT.
        /// </summary>
        [TestCaseSource(nameof(Demos))]
        public void EveryRecordedPhaseHasAColourAndAName(string demo)
        {
            var data = Load(demo);
            var phases = data.Signals.Where(s => s.Present).Select(s => s.Phase).Distinct().ToList();
            Assert.That(phases, Is.Not.Empty, demo);
            foreach (string phase in phases)
            {
                Assert.That(ReplayHud.PhaseColor(phase), Is.Not.EqualTo(ReplayHud.NoPhaseColor), $"{demo}: phase {phase} is grey");
                Assert.That(ReplayHud.PhaseLabel(phase, Network.GreenPhaseNames), Does.Not.StartWith("Phase "),
                    $"{demo}: phase {phase} has no name");
            }
        }
    }
}
