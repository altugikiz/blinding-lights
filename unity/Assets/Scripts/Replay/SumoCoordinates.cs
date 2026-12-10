// SUMO → Unity coordinate mapping (replay/CONTRACT.md "Coordinate system") and
// position lookup along a lane polyline (replay/README.md "interpolate ALONG the lane").
using UnityEngine;

namespace BlindingLights.Replay
{
    public static class SumoCoordinates
    {
        /// <summary>
        /// Contract mapping: unity_x = sumo_x - origin_x, unity_z = sumo_y - origin_y, unity_y = height.
        /// SUMO x = east → Unity +X, SUMO y = north → Unity +Z. Seen from above (+Y), +X is right and
        /// +Z is up on screen, so the map is not mirrored.
        /// </summary>
        public static Vector3 ToUnity(Vector2 sumo, Vector2 origin, float height = 0f) =>
            new Vector3(sumo.x - origin.x, height, sumo.y - origin.y);

        /// <summary>
        /// SUMO heading (0 = north, clockwise) → Unity yaw. A positive Unity Y rotation turns +Z (north)
        /// towards +X (east), i.e. clockwise seen from above, so the angle is used directly.
        /// </summary>
        public static Quaternion HeadingToRotation(float sumoAngleDeg) => Quaternion.Euler(0f, sumoAngleDeg, 0f);

        /// <summary>Fills LaneInfo.Cumulative / ShapeLength once after loading.</summary>
        public static void PrepareLane(LaneInfo lane)
        {
            var pts = lane.Shape;
            lane.Cumulative = new float[pts.Length];
            float acc = 0f;
            for (int i = 1; i < pts.Length; i++)
            {
                acc += Vector2.Distance(pts[i - 1], pts[i]);
                lane.Cumulative[i] = acc;
            }
            lane.ShapeLength = acc;
        }

        /// <summary>
        /// Point and direction at <paramref name="lanePosM"/> metres from the lane start (SUMO metres).
        /// SUMO measures lane positions on the lane's nominal length; when the drawn shape is longer or
        /// shorter, the position is scaled by shapeLength / length (SUMO's lengthGeometryFactor).
        /// </summary>
        public static Vector2 PointOnLane(LaneInfo lane, float lanePosM, out Vector2 direction)
        {
            var pts = lane.Shape;
            direction = Vector2.up;
            if (pts == null || pts.Length == 0) return Vector2.zero;
            if (pts.Length == 1) return pts[0];

            float factor = lane.LengthM > 1e-4f ? lane.ShapeLength / lane.LengthM : 1f;
            float d = Mathf.Clamp(lanePosM * factor, 0f, lane.ShapeLength);

            int seg = 1;
            while (seg < pts.Length - 1 && lane.Cumulative[seg] < d) seg++;
            float segStart = lane.Cumulative[seg - 1];
            float segLen = lane.Cumulative[seg] - segStart;
            float f = segLen > 1e-6f ? (d - segStart) / segLen : 0f;

            Vector2 a = pts[seg - 1], b = pts[seg];
            if (segLen > 1e-6f) direction = (b - a) / segLen;
            return Vector2.Lerp(a, b, f);
        }

        /// <summary>Shortest distance (m) from a SUMO point to the lane centre-line polyline.</summary>
        public static float DistanceToLane(LaneInfo lane, Vector2 p)
        {
            var pts = lane.Shape;
            if (pts.Length == 1) return Vector2.Distance(pts[0], p);
            float best = float.MaxValue;
            for (int i = 1; i < pts.Length; i++)
            {
                Vector2 a = pts[i - 1], ab = pts[i] - a;
                float len2 = ab.sqrMagnitude;
                float t = len2 > 1e-12f ? Mathf.Clamp01(Vector2.Dot(p - a, ab) / len2) : 0f;
                best = Mathf.Min(best, Vector2.Distance(a + ab * t, p));
            }
            return best;
        }

        /// <summary>SUMO lane end point (last shape point).</summary>
        public static Vector2 LaneEnd(LaneInfo lane) => lane.Shape[lane.Shape.Length - 1];

        /// <summary>SUMO lane start point (first shape point).</summary>
        public static Vector2 LaneStart(LaneInfo lane) => lane.Shape[0];
    }
}
