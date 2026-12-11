// Builds the static scene objects from NetworkData (lane centre-lines, junction outlines, one
// signal head per TLS link) and holds the placeholder colours. Used by the editor bake
// (ReplayNetworkView) and, as a fallback, at runtime.
using System.Collections.Generic;
using UnityEngine;

namespace BlindingLights.Replay
{
    public static class ReplayVisuals
    {
        public static readonly Color LaneColor = new Color(0.55f, 0.55f, 0.58f);
        public static readonly Color InternalLaneColor = new Color(0.38f, 0.38f, 0.42f);
        public static readonly Color TramTrackColor = new Color(0.85f, 0.55f, 0.15f);
        public static readonly Color JunctionColor = new Color(0.75f, 0.75f, 0.75f);

        public static readonly Color PassengerColor = new Color(0.25f, 0.55f, 0.95f);
        public static readonly Color TramColor = new Color(1.0f, 0.6f, 0.05f);
        public static readonly Color EmergencyColor = new Color(0.95f, 0.1f, 0.1f);
        public static readonly Color UnknownColor = Color.magenta;

        public const float SignalHeadHeight = 3f;
        public const float SignalHeadDiameter = 1.6f;

        private static readonly int ColorId = Shader.PropertyToID("_Color");
        private static MaterialPropertyBlock _block;

        /// <summary>Fallback when no line material asset is assigned: unlit vertex colour (built-in pipeline).</summary>
        public static Material CreateLineMaterial()
        {
            Shader shader = Shader.Find("Sprites/Default") ?? Shader.Find("Unlit/Color");
            return new Material(shader) { name = "ReplayLine (runtime)" };
        }

        /// <summary>Fallback lit material in a colour (copy of the primitive default material, whose shader is always included).</summary>
        public static Material CreateLitMaterial(Color color, string name)
        {
            var probe = GameObject.CreatePrimitive(PrimitiveType.Cube);
            var m = new Material(probe.GetComponent<Renderer>().sharedMaterial) { name = name + " (runtime)", color = color };
            if (Application.isPlaying) Object.Destroy(probe); else Object.DestroyImmediate(probe);
            return m;
        }

        /// <summary>Per-renderer colour without creating a material (works in edit and play mode, not saved).</summary>
        public static void SetColor(Renderer r, Color c)
        {
            _block ??= new MaterialPropertyBlock();
            r.GetPropertyBlock(_block);
            _block.SetColor(ColorId, c);
            r.SetPropertyBlock(_block);
        }

        /// <summary>Colour last set with <see cref="SetColor"/> (falls back to the material colour).</summary>
        public static Color GetColor(Renderer r)
        {
            _block ??= new MaterialPropertyBlock();
            r.GetPropertyBlock(_block);
            return _block.isEmpty ? r.sharedMaterial.color : _block.GetColor(ColorId);
        }

        public static void BuildNetwork(NetworkData net, Vector2 origin, Transform parent, Material lineMaterial)
        {
            var lanesRoot = new GameObject("Lanes").transform;
            lanesRoot.SetParent(parent, false);
            foreach (var lane in net.Lanes.Values)
            {
                Color color = lane.IsTramTrack ? TramTrackColor : lane.IsInternal ? InternalLaneColor : LaneColor;
                // Internal lanes slightly above normal lanes so overlaps do not flicker.
                float y = lane.IsInternal ? 0.02f : 0.01f;
                float width = Mathf.Max(0.3f, lane.WidthM * 0.8f);
                var lr = CreateLine(lane.Id, lanesRoot, lineMaterial, color, width);
                lr.positionCount = lane.Shape.Length;
                for (int i = 0; i < lane.Shape.Length; i++)
                    lr.SetPosition(i, SumoCoordinates.ToUnity(lane.Shape[i], origin, y));
            }

            var junctionRoot = new GameObject("Junctions").transform;
            junctionRoot.SetParent(parent, false);
            foreach (var j in net.Junctions)
            {
                if (j.Shape == null || j.Shape.Length < 2) continue;
                var lr = CreateLine(j.Id, junctionRoot, lineMaterial, JunctionColor, 0.25f);
                lr.loop = true;
                lr.positionCount = j.Shape.Length;
                for (int i = 0; i < j.Shape.Length; i++)
                    lr.SetPosition(i, SumoCoordinates.ToUnity(j.Shape[i], origin, 0.03f));
            }
        }

        /// <summary>
        /// One sphere per TLS link, at the link's stop line. Several links share a stop line (one per
        /// movement of the same incoming lane), so heads of the same stop line are spread sideways
        /// across the lane, ordered by link index. Returns renderers indexed by link index.
        /// </summary>
        public static Renderer[] BuildSignalHeads(NetworkData net, Vector2 origin, Transform parent, Material signalMaterial)
        {
            var root = new GameObject("SignalHeads").transform;
            root.SetParent(parent, false);
            var heads = new Renderer[net.StateStringLength];

            var groups = new Dictionary<Vector2, List<TlsLink>>();
            foreach (var link in net.Links)
            {
                if (!groups.TryGetValue(link.StopLine, out var g)) groups[link.StopLine] = g = new List<TlsLink>();
                g.Add(link);
            }

            foreach (var kv in groups)
            {
                var links = kv.Value;
                links.Sort((a, b) => a.Index.CompareTo(b.Index));

                // Perpendicular to the incoming lane's last segment (fallback: SUMO x axis).
                Vector2 side = Vector2.right;
                if (net.Lanes.TryGetValue(links[0].IncomingLane, out var lane) && lane.Shape.Length >= 2)
                {
                    Vector2 dir = (lane.Shape[lane.Shape.Length - 1] - lane.Shape[lane.Shape.Length - 2]).normalized;
                    side = new Vector2(dir.y, -dir.x); // right-hand side of travel direction
                }

                float spacing = SignalHeadDiameter * 1.1f;
                for (int i = 0; i < links.Count; i++)
                {
                    float offset = (i - (links.Count - 1) * 0.5f) * spacing;
                    Vector2 p = kv.Key + side * offset;
                    var go = GameObject.CreatePrimitive(PrimitiveType.Sphere);
                    go.name = $"Link{links[i].Index:00}_{links[i].Direction}";
                    RemoveCollider(go);
                    go.transform.SetParent(root, false);
                    go.transform.position = SumoCoordinates.ToUnity(p, origin, SignalHeadHeight);
                    go.transform.localScale = Vector3.one * SignalHeadDiameter;
                    var r = go.GetComponent<Renderer>();
                    r.sharedMaterial = signalMaterial;
                    r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
                    SetColor(r, Color.gray);
                    if (links[i].Index >= 0 && links[i].Index < heads.Length) heads[links[i].Index] = r;
                }
            }
            return heads;
        }

        /// <summary>Colour of one TLS state character (phases.json → state_char_legend).</summary>
        public static Color SignalColor(char c)
        {
            switch (c)
            {
                case 'G': return new Color(0.1f, 1f, 0.2f);     // protected green
                case 'g': return new Color(0.05f, 0.55f, 0.1f); // permissive green
                case 'y': case 'Y': return new Color(1f, 0.85f, 0f);
                case 'r': case 'R': return new Color(0.9f, 0.05f, 0.05f);
                default: return Color.gray;                      // not in the v1.0 legend
            }
        }

        public static Color VehicleColor(VehicleKind kind)
        {
            switch (kind)
            {
                case VehicleKind.Passenger: return PassengerColor;
                case VehicleKind.Tram: return TramColor;
                case VehicleKind.Emergency: return EmergencyColor;
                default: return UnknownColor;
            }
        }

        public static float VehicleHeight(VehicleKind kind)
        {
            switch (kind)
            {
                case VehicleKind.Tram: return 3.2f;
                case VehicleKind.Emergency: return 2.4f;
                default: return 1.5f;
            }
        }

        public static void RemoveCollider(GameObject go)
        {
            var c = go.GetComponent<Collider>();
            if (c == null) return;
            if (Application.isPlaying) Object.Destroy(c); else Object.DestroyImmediate(c);
        }

        private static LineRenderer CreateLine(string name, Transform parent, Material material, Color color, float width)
        {
            var go = new GameObject(name);
            go.transform.SetParent(parent, false);
            // Lay the line flat on the ground: TransformZ alignment with the transform facing down.
            go.transform.rotation = Quaternion.Euler(90f, 0f, 0f);
            var lr = go.AddComponent<LineRenderer>();
            lr.useWorldSpace = true;
            lr.alignment = LineAlignment.TransformZ;
            lr.sharedMaterial = material;
            lr.startColor = lr.endColor = color;
            lr.startWidth = lr.endWidth = width;
            lr.numCapVertices = 2;
            lr.numCornerVertices = 2;
            lr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            lr.receiveShadows = false;
            return lr;
        }
    }
}
