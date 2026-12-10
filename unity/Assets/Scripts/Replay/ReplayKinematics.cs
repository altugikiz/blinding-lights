// Vehicle placement between the 1 s samples, kept free of MonoBehaviour state so the
// playback rules can be unit-tested (Assets/Tests/EditMode).
//
// The vehicle's front point moves along a lane path: the lane at second t, any lanes it passed
// within the second (short junction lanes are often skipped between two samples), and the lane at
// second t+1. Its heading is the direction of the path just behind the front point, so boxes turn
// with the curved junction lanes instead of rotating linearly between two recorded angles.
using System.Collections.Generic;
using UnityEngine;

namespace BlindingLights.Replay
{
    public enum InterpolationMode
    {
        Sample,        // alpha = 0 or no next sample: the recorded point
        SameLane,      // lane position interpolated on one lane shape
        LaneChain,     // lane a → (up to MaxIntermediateLanes lanes) → lane b, all touching end to start
        LaneChange,    // path to a lane of b's edge (lateral lane change); the sideways offset is blended in
        StraightLine,  // anything else (unknown lane, no path): straight x,y lerp
    }

    public static class ReplayKinematics
    {
        /// <summary>Max gap (m) between the end of one lane and the start of the next to treat them as connected.</summary>
        public const float LaneContactTolerance = 1.0f;

        /// <summary>Lanes a vehicle may pass completely between two 1 s samples (short junction lanes).</summary>
        public const int MaxIntermediateLanes = 3;

        /// <summary>Length (m) of the path chord behind the front point used for the heading.</summary>
        public const float HeadingChord = 1.0f;

        private static readonly List<LaneInfo> PathBuffer = new List<LaneInfo>(8);

        /// <summary>Front-bumper position only (see <see cref="Interpolate"/>).</summary>
        public static Vector2 InterpolateFront(NetworkData net, VehicleSample a, VehicleSample? b, float alpha,
                                               out InterpolationMode mode) =>
            Interpolate(net, a, b, alpha, out mode, out _);

        /// <summary>
        /// Front-bumper position (SUMO metres) and heading (degrees, 0 = north, clockwise) between sample a
        /// (second t) and b (second t+1). <paramref name="alpha"/> is the fraction of the second.
        /// </summary>
        public static Vector2 Interpolate(NetworkData net, VehicleSample a, VehicleSample? bOpt, float alpha,
                                          out InterpolationMode mode, out float headingDeg)
        {
            net.Lanes.TryGetValue(a.LaneId, out LaneInfo la);

            if (!bOpt.HasValue || alpha <= 0f)
            {
                mode = InterpolationMode.Sample;
                headingDeg = la != null ? HeadingOnPath(Single(la), a.LanePosM, a.AngleDeg) : a.AngleDeg;
                return a.Position;
            }

            VehicleSample b = bOpt.Value;
            net.Lanes.TryGetValue(b.LaneId, out LaneInfo lb);
            List<LaneInfo> path = la != null && lb != null ? FindPath(net, la, lb, a.LanePosM, b.LanePosM) : null;

            if (path == null)
            {
                mode = InterpolationMode.StraightLine;
                headingDeg = Mathf.LerpAngle(a.AngleDeg, b.AngleDeg, alpha);
                return Vector2.Lerp(a.Position, b.Position, alpha);
            }

            LaneInfo endLane = path[path.Count - 1];
            bool laneChange = !ReferenceEquals(endLane, lb);
            mode = laneChange ? InterpolationMode.LaneChange
                : path.Count == 1 ? InterpolationMode.SameLane : InterpolationMode.LaneChain;

            // Distance along the path, measured from the start of lane a. On a lane change, b's lane position
            // is used on the sibling lane of the same edge (sibling lanes have nearly the same length).
            float endPos = laneChange ? Mathf.Min(b.LanePosM, endLane.LengthM) : b.LanePosM;
            float end = endPos;
            for (int i = 0; i < path.Count - 1; i++) end += path[i].LengthM;
            float s = Mathf.Lerp(a.LanePosM, end, alpha);

            Vector2 front = PointOnPath(path, s, out _);
            headingDeg = HeadingOnPath(path, s, Mathf.LerpAngle(a.AngleDeg, b.AngleDeg, alpha));
            if (laneChange)
            {
                // Sideways offset from the sibling lane to b's lane, added gradually over the second.
                Vector2 offset = b.Position - SumoCoordinates.PointOnLane(endLane, endPos, out _);
                front += offset * alpha;
            }
            return front;
        }

        /// <summary>Recorded SUMO heading, interpolated the short way round (used by straight-line moves).</summary>
        public static float InterpolateHeading(VehicleSample a, VehicleSample? b, float alpha) =>
            b.HasValue && alpha > 0f ? Mathf.LerpAngle(a.AngleDeg, b.Value.AngleDeg, alpha) : a.AngleDeg;

        /// <summary>
        /// Box centre in SUMO metres: the front point moved back by half the vehicle length along the
        /// heading when <paramref name="positionIsFrontBumper"/> is set.
        /// </summary>
        public static Vector2 BoxCentre(Vector2 front, float headingDeg, float lengthM, bool positionIsFrontBumper)
        {
            if (!positionIsFrontBumper) return front;
            float rad = headingDeg * Mathf.Deg2Rad;
            var forward = new Vector2(Mathf.Sin(rad), Mathf.Cos(rad)); // SUMO: x = east, y = north
            return front - forward * (lengthM * 0.5f);
        }

        /// <summary>
        /// The lanes the player walks between samples a and b, plus b's own lane on a lane change
        /// (null: straight line). For tests and tools.
        /// </summary>
        public static LaneInfo[] PathLanes(NetworkData net, VehicleSample a, VehicleSample b)
        {
            if (!net.Lanes.TryGetValue(a.LaneId, out LaneInfo la) || !net.Lanes.TryGetValue(b.LaneId, out LaneInfo lb)) return null;
            var path = FindPath(net, la, lb, a.LanePosM, b.LanePosM);
            if (path == null) return null;
            var lanes = new List<LaneInfo>(path);
            if (!lanes.Contains(lb)) lanes.Add(lb);
            return lanes.ToArray();
        }

        // ------------------------------------------------------------------ lane graph

        /// <summary>Fills NetworkData.Successors: lanes whose first shape point touches a lane's last one.</summary>
        public static void BuildSuccessors(NetworkData net)
        {
            net.Successors.Clear();
            net.PathCache.Clear();
            foreach (var from in net.Lanes.Values)
            {
                var list = new List<LaneInfo>();
                Vector2 end = SumoCoordinates.LaneEnd(from);
                foreach (var to in net.Lanes.Values)
                    if (to != from && Vector2.Distance(end, SumoCoordinates.LaneStart(to)) <= LaneContactTolerance)
                        list.Add(to);
                net.Successors[from.Id] = list;
            }
        }

        /// <summary>
        /// Lanes from <paramref name="la"/> to <paramref name="lb"/> (both included) or, when lb itself is not
        /// reachable, to another lane of lb's edge (the vehicle also changed lane). Null when neither is reachable
        /// through at most <see cref="MaxIntermediateLanes"/> connected lanes. Same lane or same edge: only when
        /// the vehicle moved forward. Breadth-first, so the path with the fewest lanes wins.
        /// </summary>
        private static List<LaneInfo> FindPath(NetworkData net, LaneInfo la, LaneInfo lb, float posA, float posB)
        {
            PathBuffer.Clear();
            bool sameEdge = la.EdgeId == lb.EdgeId;
            if (ReferenceEquals(la, lb) || sameEdge)
            {
                // Same lane, or a lateral lane change on the same edge: walk lane a (forward only).
                if (posB < posA - 0.5f) return null;
                PathBuffer.Add(la);
                return PathBuffer;
            }

            var key = (la.Id, lb.Id);
            if (!net.PathCache.TryGetValue(key, out LaneInfo[] cached))
            {
                // Prefer the exact lane; otherwise a lane of b's edge (lane change within the same second).
                cached = SearchPath(net, la, l => ReferenceEquals(l, lb)) ?? SearchPath(net, la, l => l.EdgeId == lb.EdgeId);
                net.PathCache[key] = cached;
            }
            if (cached == null) return null;
            PathBuffer.AddRange(cached);
            return PathBuffer;
        }

        private static LaneInfo[] SearchPath(NetworkData net, LaneInfo la, System.Func<LaneInfo, bool> isTarget)
        {
            var frontier = new List<List<LaneInfo>> { new List<LaneInfo> { la } };
            for (int depth = 0; depth <= MaxIntermediateLanes; depth++)
            {
                var next = new List<List<LaneInfo>>();
                foreach (var p in frontier)
                {
                    if (!net.Successors.TryGetValue(p[p.Count - 1].Id, out var succ)) continue;
                    foreach (var s in succ)
                    {
                        if (p.Contains(s)) continue;
                        var q = new List<LaneInfo>(p) { s };
                        if (isTarget(s)) return q.ToArray();
                        next.Add(q);
                    }
                }
                frontier = next;
            }
            return null;
        }

        // ------------------------------------------------------------------ geometry on a lane path

        private static readonly List<LaneInfo> SingleBuffer = new List<LaneInfo>(1);

        private static List<LaneInfo> Single(LaneInfo lane)
        {
            SingleBuffer.Clear();
            SingleBuffer.Add(lane);
            return SingleBuffer;
        }

        /// <summary>
        /// Point at distance <paramref name="s"/> along the path (s measured from the start of the first lane;
        /// clamped to the path). Lane lengths are SUMO lengths, as are vehicle lane positions.
        /// </summary>
        private static Vector2 PointOnPath(List<LaneInfo> path, float s, out Vector2 direction)
        {
            for (int i = 0; i < path.Count; i++)
            {
                LaneInfo lane = path[i];
                if (s <= lane.LengthM || i == path.Count - 1)
                    return SumoCoordinates.PointOnLane(lane, Mathf.Max(0f, s), out direction);
                s -= lane.LengthM;
            }
            direction = Vector2.up;
            return Vector2.zero;
        }

        /// <summary>
        /// Heading from the chord between the path point <see cref="HeadingChord"/> metres behind s and s
        /// itself. The rear point is clamped to the start of the first lane; if less than 0.25 m of chord is
        /// left, the lane direction at s is used, and if that is undefined, <paramref name="fallbackDeg"/>.
        /// </summary>
        private static float HeadingOnPath(List<LaneInfo> path, float s, float fallbackDeg)
        {
            Vector2 front = PointOnPath(path, s, out Vector2 dir);
            float rearS = Mathf.Max(0f, s - HeadingChord);
            Vector2 chord = front - PointOnPath(path, rearS, out _);
            if (chord.sqrMagnitude < 0.25f * 0.25f) chord = dir;
            if (chord.sqrMagnitude < 1e-8f) return fallbackDeg;
            return Mathf.Atan2(chord.x, chord.y) * Mathf.Rad2Deg; // 0 = north, clockwise
        }
    }
}
