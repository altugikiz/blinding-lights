// Builds the static scene objects from NetworkData and holds the colours:
//  - ground: a ground plane, a road surface mesh (lanes + junction areas), tram beds with rails;
//  - lines: one LineRenderer per lane (lane separator, or a thin guide line on junction and tram
//    lanes) and per junction outline;
//  - signals: one traffic light per TLS link on a mast arm over its stop line, a lamp that sits on
//    the red / yellow / green lens of the state, and a ground mark past the stop line whose SHAPE
//    tells the state (bar = red, diamond = yellow, filled triangle = G, hollow triangle = g).
// Used by the editor bake (ReplayNetworkView) and, as a fallback, at runtime. Visual only: the
// lane shapes, stop lines and states all come from the replay network and signals files.
using System.Collections.Generic;
using UnityEngine;

namespace BlindingLights.Replay
{
    public static class ReplayVisuals
    {
        public static readonly Color LaneColor = new Color(0.92f, 0.92f, 0.88f);          // lane separator paint
        public static readonly Color InternalLaneColor = new Color(1f, 1f, 1f, 0.10f);    // faint guide on junction lanes
        public static readonly Color TramTrackColor = new Color(0.85f, 0.55f, 0.15f);
        public static readonly Color JunctionColor = new Color(0.85f, 0.85f, 0.80f, 0.35f);
        public static readonly Color AsphaltColor = new Color(0.19f, 0.20f, 0.22f);
        public static readonly Color TramBedColor = new Color(0.47f, 0.45f, 0.42f);
        public static readonly Color RailColor = new Color(0.62f, 0.63f, 0.66f);
        public static readonly Color GroundColor = new Color(0.37f, 0.43f, 0.31f);
        public static readonly Color PoleColor = new Color(0.33f, 0.35f, 0.40f);
        public static readonly Color LensOffColor = new Color(0.06f, 0.06f, 0.07f);

        public static readonly Color PassengerColor = new Color(0.25f, 0.55f, 0.95f);
        public static readonly Color TramColor = new Color(1.0f, 0.6f, 0.05f);
        public static readonly Color EmergencyColor = new Color(0.95f, 0.1f, 0.1f);
        public static readonly Color UnknownColor = Color.magenta;

        /// <summary>Height of the lamp centres (yellow lens) above the road.</summary>
        public const float SignalHeadHeight = 5.2f;
        /// <summary>The housing model is about 0.14 units high; scaled to ~1.7 m so it reads from the default camera.</summary>
        public const float SignalHousingScale = 12f;
        /// <summary>Lens centres in housing units (Kenney traffic-light-object-vertical: lenses on +X, red on top).</summary>
        public static readonly Vector3 LensRed = new Vector3(0.0385f, 0.041f, 0f);
        public static readonly Vector3 LensYellow = new Vector3(0.0385f, 0f, 0f);
        public static readonly Vector3 LensGreen = new Vector3(0.0385f, -0.041f, 0f);
        private const float LensRadius = 0.0175f;
        public const float MastArmHeight = SignalHeadHeight + 0.0625f * SignalHousingScale;
        /// <summary>Ground mark: centre this far past the stop line, this deep along the lane.</summary>
        public const float MarkOffset = 1.8f, MarkDepth = 2.4f;
        /// <summary>Tram rails: drawn at standard gauge 1.435 m (visual only, not a measured value).</summary>
        private const float RailGauge = 1.435f, RailWidth = 0.12f;

        private static readonly int ColorId = Shader.PropertyToID("_Color");
        private static MaterialPropertyBlock _block;

        /// <summary>Fallback when no line material asset is assigned: unlit vertex colour (built-in pipeline).</summary>
        public static Material CreateLineMaterial()
        {
            Shader shader = Shader.Find("Sprites/Default") ?? Shader.Find("Unlit/Color");
            return new Material(shader) { name = "ReplayLine (runtime)" };
        }

        private static Material _defaultMaterial;
        /// <summary>The material of Unity's primitives (its shader is always included in builds).</summary>
        public static Material DefaultMaterial
        {
            get
            {
                if (_defaultMaterial != null) return _defaultMaterial;
                var probe = GameObject.CreatePrimitive(PrimitiveType.Cube);
                _defaultMaterial = probe.GetComponent<Renderer>().sharedMaterial;
                DestroyObject(probe);
                return _defaultMaterial;
            }
        }

        public static void DestroyObject(Object o)
        {
            if (o == null) return;
            if (Application.isPlaying) Object.Destroy(o); else Object.DestroyImmediate(o);
        }

        /// <summary>Fallback lit material in a colour (copy of the primitive default material, whose shader is always included).</summary>
        public static Material CreateLitMaterial(Color color, string name)
        {
            return new Material(DefaultMaterial) { name = name + " (runtime)", color = color, hideFlags = HideFlags.DontSave };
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

        // ------------------------------------------------------------------ ground and lanes

        public static void BuildNetwork(NetworkData net, Vector2 origin, Transform parent, Material lineMaterial, ReplayModelSet models)
        {
            Vector3 centre = SumoCoordinates.ToUnity(MeanStopLine(net), origin);
            BuildGround(net, origin, parent, models, centre);

            BuildStreetLamps(net, origin, parent, models);

            var lanesRoot = new GameObject("Lanes").transform;
            lanesRoot.SetParent(parent, false);
            Material dash = models != null && models.dashMaterial != null ? models.dashMaterial : lineMaterial;
            foreach (var lane in net.Lanes.Values)
            {
                LineRenderer lr;
                Vector2[] line;
                if (lane.IsTramTrack)
                {
                    lr = CreateLine(lane.Id, lanesRoot, lineMaterial, TramTrackColor, 0.2f);
                    line = lane.Shape;
                }
                else if (lane.IsInternal)
                {
                    lr = CreateLine(lane.Id, lanesRoot, lineMaterial, InternalLaneColor, 0.15f);
                    line = lane.Shape;
                }
                else
                {
                    // Separator on the lane's left edge: solid next to the opposite direction / median, dashed between lanes.
                    bool leftmost = !net.Lanes.ContainsKey(lane.EdgeId + "_" + (lane.Index + 1));
                    lr = leftmost
                        ? CreateLine(lane.Id, lanesRoot, lineMaterial, LaneColor, 0.22f)
                        : CreateLine(lane.Id, lanesRoot, dash, LaneColor, 0.18f, dashPeriod: 9f);
                    line = Offset(lane.Shape, lane.WidthM * 0.5f);
                }
                lr.positionCount = line.Length;
                for (int i = 0; i < line.Length; i++)
                    lr.SetPosition(i, SumoCoordinates.ToUnity(line[i], origin, 0.05f));
            }

            var junctionRoot = new GameObject("Junctions").transform;
            junctionRoot.SetParent(parent, false);
            foreach (var j in net.Junctions)
            {
                if (j.Shape == null || j.Shape.Length < 2) continue;
                var lr = CreateLine(j.Id, junctionRoot, lineMaterial, JunctionColor, 0.2f);
                lr.loop = true;
                lr.positionCount = j.Shape.Length;
                for (int i = 0; i < j.Shape.Length; i++)
                    lr.SetPosition(i, SumoCoordinates.ToUnity(j.Shape[i], origin, 0.04f));
            }
        }

        private static void BuildGround(NetworkData net, Vector2 origin, Transform parent, ReplayModelSet models, Vector3 centre)
        {
            var root = new GameObject("Ground").transform;
            root.SetParent(parent, false);

            var ground = new MeshBuilder();
            const float half = 3000f;
            ground.Quad(centre + new Vector3(-half, -0.06f, -half), centre + new Vector3(-half, -0.06f, half),
                        centre + new Vector3(half, -0.06f, half), centre + new Vector3(half, -0.06f, -half));
            CreateMeshObject("GroundPlane", root, ground.ToMesh("Ground plane"),
                Pick(models != null ? models.groundMaterial : null, GroundColor, "Ground"), receiveShadows: true);

            var road = new MeshBuilder();
            var bed = new MeshBuilder();
            var rails = new MeshBuilder();
            foreach (var j in net.Junctions)
                if (j.Shape != null && j.Shape.Length >= 3) road.Polygon(j.Shape, origin, -0.01f);
            foreach (var lane in net.Lanes.Values)
            {
                if (lane.Shape.Length < 2) continue;
                if (lane.IsTramTrack)
                {
                    bed.Ribbon(lane.Shape, origin, lane.WidthM * 0.5f, -lane.WidthM * 0.5f, 0.012f);
                    foreach (float side in new[] { -1f, 1f })
                    {
                        float c = side * RailGauge * 0.5f;
                        rails.Ribbon(lane.Shape, origin, c + RailWidth * 0.5f, c - RailWidth * 0.5f, 0.03f);
                    }
                }
                else
                {
                    road.Ribbon(lane.Shape, origin, lane.WidthM * 0.5f + 0.1f, -lane.WidthM * 0.5f - 0.1f, 0f);
                }
            }
            CreateMeshObject("RoadSurface", root, road.ToMesh("Road surface"),
                Pick(models != null ? models.roadMaterial : null, AsphaltColor, "Road"), receiveShadows: true);
            CreateMeshObject("TramBed", root, bed.ToMesh("Tram bed"),
                Pick(models != null ? models.tramBedMaterial : null, TramBedColor, "TramBed"), receiveShadows: true);
            CreateMeshObject("Rails", root, rails.ToMesh("Rails"),
                Pick(models != null ? models.railMaterial : null, RailColor, "Rail"), receiveShadows: true);
        }

        /// <summary>
        /// Street lamps along the right side of the roads, every ~45 m, merged into one mesh. Decoration only:
        /// the positions are not from any map. Lamps closer than 1 m to any lane are left out.
        /// </summary>
        private static void BuildStreetLamps(NetworkData net, Vector2 origin, Transform parent, ReplayModelSet models)
        {
            if (models == null || models.streetLamp == null) return;
            const float spacing = 45f, scale = 12f, roadGap = 1.6f;
            var source = models.streetLamp.GetComponentInChildren<MeshFilter>();
            if (source == null || source.sharedMesh == null) return;

            var parts = new List<CombineInstance>();
            foreach (var lane in net.Lanes.Values)
            {
                if (lane.IsInternal || lane.IsTramTrack || lane.Index != 0 || lane.ShapeLength < spacing) continue;
                for (float d = spacing * 0.5f; d < lane.ShapeLength - 12f; d += spacing)
                {
                    Vector2 on = SumoCoordinates.PointOnLane(lane, d * lane.LengthM / lane.ShapeLength, out Vector2 dir);
                    Vector2 right = new Vector2(dir.y, -dir.x);
                    Vector2 p = on + right * (lane.WidthM * 0.5f + roadGap);
                    if (TooCloseToALane(net, p, 1f)) continue;
                    // The model's arm points to -Z; turn it over the road (to the left of the lamp).
                    Quaternion rot = Quaternion.LookRotation(new Vector3(right.x, 0f, right.y), Vector3.up);
                    parts.Add(new CombineInstance
                    {
                        mesh = source.sharedMesh,
                        transform = Matrix4x4.TRS(SumoCoordinates.ToUnity(p, origin), rot, Vector3.one * scale) * source.transform.localToWorldMatrix,
                    });
                }
            }
            if (parts.Count == 0) return;
            var mesh = new Mesh { name = "Street lamps (decoration)", indexFormat = UnityEngine.Rendering.IndexFormat.UInt32 };
            mesh.CombineMeshes(parts.ToArray(), true, true);
            CreateMeshObject("StreetLamps (decoration)", parent, mesh, Pick(models.decorationMaterial, PoleColor, "Decoration"), receiveShadows: true);
        }

        private static bool TooCloseToALane(NetworkData net, Vector2 p, float margin)
        {
            foreach (var lane in net.Lanes.Values)
                if (SumoCoordinates.DistanceToLane(lane, p) < lane.WidthM * 0.5f + margin) return true;
            return false;
        }

        // ------------------------------------------------------------------ signals

        /// <summary>
        /// One traffic light per TLS link on a mast arm over its stop line. Links of one incoming lane sit
        /// side by side across that lane, from right (lowest link index, the right turn) to left. Returns the
        /// lamp renderer per link index; <paramref name="marks"/> gets the ground mark per link index.
        /// </summary>
        public static Renderer[] BuildSignalHeads(NetworkData net, Vector2 origin, Transform parent, Material signalMaterial,
                                                  ReplayModelSet models, out MeshFilter[] marks)
        {
            var root = new GameObject("SignalHeads").transform;
            root.SetParent(parent, false);
            var markRoot = new GameObject("SignalMarks").transform;
            markRoot.SetParent(parent, false);
            var heads = new Renderer[net.StateStringLength];
            marks = new MeshFilter[net.StateStringLength];

            Material housingMaterial = models != null ? models.signalHousingMaterial : null;
            Material lensOff = Pick(models != null ? models.lensOffMaterial : null, LensOffColor, "LensOff");
            Material pole = Pick(models != null ? models.poleMaterial : null, PoleColor, "Pole");
            GameObject housing = models != null ? models.signalHousing : null;

            // Approach (incoming edge) → its incoming lanes → links of each lane.
            var approaches = new SortedDictionary<string, SortedDictionary<int, List<TlsLink>>>(System.StringComparer.Ordinal);
            foreach (var link in net.Links)
            {
                if (!net.Lanes.TryGetValue(link.IncomingLane, out var lane)) continue;
                if (!approaches.TryGetValue(lane.EdgeId, out var lanes))
                    approaches[lane.EdgeId] = lanes = new SortedDictionary<int, List<TlsLink>>();
                if (!lanes.TryGetValue(lane.Index, out var list)) lanes[lane.Index] = list = new List<TlsLink>();
                list.Add(link);
            }

            foreach (var approach in approaches)
            {
                var headPoints = new List<Vector2>();
                Vector2 dir = Vector2.up, right = Vector2.right, poleBase = Vector2.zero;
                bool first = true;
                foreach (var laneLinks in approach.Value)
                {
                    var links = laneLinks.Value;
                    links.Sort((a, b) => a.Index.CompareTo(b.Index));
                    var lane = net.Lanes[links[0].IncomingLane];
                    dir = LaneEndDirection(lane);
                    right = new Vector2(dir.y, -dir.x);
                    float slot = lane.WidthM / links.Count;
                    float spacing = Mathf.Min(0.85f, slot);
                    if (first)
                    {
                        // Pole beside the rightmost lane; on tram tracks on the left (between the two tracks).
                        poleBase = links[0].StopLine + (lane.IsTramTrack ? -right * 1.7f : right * (lane.WidthM * 0.5f + 1.0f));
                        first = false;
                    }

                    for (int i = 0; i < links.Count; i++)
                    {
                        var link = links[i];
                        float across = ((links.Count - 1) * 0.5f - i);
                        Vector2 p = link.StopLine + right * (across * spacing);
                        headPoints.Add(p);
                        var head = BuildHead(link, p, dir, origin, root, housing, housingMaterial, lensOff, signalMaterial);
                        if (link.Index >= 0 && link.Index < heads.Length) heads[link.Index] = head;

                        Vector2 m = link.StopLine + right * (across * slot) + dir * MarkOffset;
                        var mark = BuildMark(link, m, dir, slot * 0.85f, origin, markRoot, signalMaterial);
                        if (link.Index >= 0 && link.Index < marks.Length) marks[link.Index] = mark;
                    }
                }
                BuildMast(approach.Key, poleBase, headPoints, origin, root, pole);
            }
            return heads;
        }

        private static Renderer BuildHead(TlsLink link, Vector2 p, Vector2 dir, Vector2 origin, Transform parent,
                                          GameObject housing, Material housingMaterial, Material lensOff, Material lampMaterial)
        {
            var head = new GameObject($"Link{link.Index:00}_{link.Direction}").transform;
            head.SetParent(parent, false);
            head.position = SumoCoordinates.ToUnity(p, origin, SignalHeadHeight);
            Vector3 towardsDrivers = -new Vector3(dir.x, 0f, dir.y);
            head.rotation = Quaternion.LookRotation(Vector3.Cross(towardsDrivers, Vector3.up), Vector3.up); // +X faces the drivers
            head.localScale = Vector3.one * SignalHousingScale;

            if (housing != null)
            {
                var h = Object.Instantiate(housing, head, false);
                h.name = "Housing";
                foreach (var r in h.GetComponentsInChildren<Renderer>())
                {
                    if (housingMaterial != null) r.sharedMaterial = housingMaterial;
                    r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
                }
                foreach (var lens in new[] { LensRed, LensYellow, LensGreen })
                    CreateDisc("LensOff", head, lens + new Vector3(0.002f, 0f, 0f), LensRadius, lensOff);
            }

            var lamp = CreateDisc("Lamp", head, LampPosition('?'), housing != null ? LensRadius * 1.1f : 0.04f, lampMaterial);
            SetColor(lamp, Color.gray);
            return lamp;
        }

        private static MeshFilter BuildMark(TlsLink link, Vector2 p, Vector2 dir, float width, Vector2 origin, Transform parent, Material material)
        {
            var go = new GameObject($"Mark{link.Index:00}_{link.Direction}", typeof(MeshFilter), typeof(MeshRenderer));
            go.transform.SetParent(parent, false);
            go.transform.position = SumoCoordinates.ToUnity(p, origin, 0.06f);
            go.transform.rotation = Quaternion.LookRotation(new Vector3(dir.x, 0f, dir.y), Vector3.up);
            go.transform.localScale = new Vector3(width, 1f, MarkDepth);
            var r = go.GetComponent<MeshRenderer>();
            r.sharedMaterial = material;
            r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            r.receiveShadows = false;
            return go.GetComponent<MeshFilter>();
        }

        private static void BuildMast(string name, Vector2 poleBase, List<Vector2> heads, Vector2 origin, Transform parent, Material material)
        {
            if (heads.Count == 0) return;
            // Arm from the pole to the farthest head (plus a little).
            Vector2 far = heads[0];
            foreach (var h in heads)
                if ((h - poleBase).sqrMagnitude > (far - poleBase).sqrMagnitude) far = h;
            Vector2 along = (far - poleBase).normalized;
            far += along * 0.6f;

            var mast = new GameObject("Mast_" + name).transform;
            mast.SetParent(parent, false);

            var poleGo = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
            poleGo.name = "Pole";
            RemoveCollider(poleGo);
            poleGo.transform.SetParent(mast, false);
            poleGo.transform.position = SumoCoordinates.ToUnity(poleBase, origin, (MastArmHeight + 0.3f) * 0.5f);
            poleGo.transform.localScale = new Vector3(0.28f, (MastArmHeight + 0.3f) * 0.5f, 0.28f);
            poleGo.GetComponent<Renderer>().sharedMaterial = material;

            var arm = GameObject.CreatePrimitive(PrimitiveType.Cube);
            arm.name = "Arm";
            RemoveCollider(arm);
            arm.transform.SetParent(mast, false);
            Vector3 a = SumoCoordinates.ToUnity(poleBase, origin, MastArmHeight + 0.1f);
            Vector3 b = SumoCoordinates.ToUnity(far, origin, MastArmHeight + 0.1f);
            arm.transform.position = (a + b) * 0.5f;
            arm.transform.rotation = Quaternion.LookRotation(b - a, Vector3.up);
            arm.transform.localScale = new Vector3(0.2f, 0.2f, Vector3.Distance(a, b));
            arm.GetComponent<Renderer>().sharedMaterial = material;
        }

        /// <summary>Lamp position in housing units: on the lens of the state (red top, yellow middle, green bottom).</summary>
        public static Vector3 LampPosition(char c)
        {
            Vector3 lens;
            switch (c)
            {
                case 'r': case 'R': lens = LensRed; break;
                case 'G': case 'g': lens = LensGreen; break;
                default: lens = LensYellow; break; // yellow, and unknown/no data (shown grey)
            }
            return lens + new Vector3(0.004f, 0f, 0f);
        }

        /// <summary>Ground mark shape of a state: bar = red, diamond = yellow, filled triangle = G, hollow triangle = g.</summary>
        public static Mesh MarkMesh(char c)
        {
            switch (c)
            {
                case 'r': case 'R': return MarkMeshes.Bar;
                case 'y': case 'Y': return MarkMeshes.Diamond;
                case 'G': return MarkMeshes.Triangle;
                case 'g': return MarkMeshes.HollowTriangle;
                default: return null;
            }
        }

        /// <summary>Plain-language name of a state character, for the panel and the legend.</summary>
        public static string SignalStateName(char c)
        {
            switch (c)
            {
                case 'G': return "green (protected)";
                case 'g': return "green (yield)";
                case 'y': case 'Y': return "yellow";
                case 'r': case 'R': return "red";
                default: return "no data";
            }
        }

        private static class MarkMeshes
        {
            private static Mesh _bar, _diamond, _triangle, _hollow;
            public static Mesh Bar => _bar != null ? _bar : _bar = Make("Mark bar (red)", b =>
                b.Quad(V(-0.5f, -0.5f), V(-0.5f, -0.05f), V(0.5f, -0.05f), V(0.5f, -0.5f)));
            public static Mesh Diamond => _diamond != null ? _diamond : _diamond = Make("Mark diamond (yellow)", b =>
                b.Quad(V(0f, -0.4f), V(-0.45f, 0f), V(0f, 0.4f), V(0.45f, 0f)));
            public static Mesh Triangle => _triangle != null ? _triangle : _triangle = Make("Mark triangle (G)", b =>
                b.Tri(V(-0.5f, -0.5f), V(0f, 0.5f), V(0.5f, -0.5f)));
            public static Mesh HollowTriangle => _hollow != null ? _hollow : _hollow = Make("Mark hollow triangle (g)", b =>
            {
                Vector3[] o = { V(-0.5f, -0.5f), V(0f, 0.5f), V(0.5f, -0.5f) };
                Vector3 c = (o[0] + o[1] + o[2]) / 3f;
                for (int i = 0; i < 3; i++)
                {
                    int n = (i + 1) % 3;
                    b.Quad(o[i], o[n], c + (o[n] - c) * 0.45f, c + (o[i] - c) * 0.45f);
                }
            });

            private static Vector3 V(float x, float z) => new Vector3(x, 0f, z);

            private static Mesh Make(string name, System.Action<MeshBuilder> fill)
            {
                var b = new MeshBuilder();
                fill(b);
                return b.ToMesh(name, HideFlags.HideAndDontSave);
            }
        }

        // ------------------------------------------------------------------ geometry helpers

        private static Vector2 MeanStopLine(NetworkData net)
        {
            Vector2 sum = Vector2.zero;
            foreach (var l in net.Links) sum += l.StopLine;
            return net.Links.Count > 0 ? sum / net.Links.Count : net.Origin;
        }

        private static Vector2 LaneEndDirection(LaneInfo lane)
        {
            if (lane.Shape.Length < 2) return Vector2.up;
            return (lane.Shape[lane.Shape.Length - 1] - lane.Shape[lane.Shape.Length - 2]).normalized;
        }

        /// <summary>Polyline moved sideways by <paramref name="d"/> metres (positive = left of the direction of travel).</summary>
        public static Vector2[] Offset(Vector2[] pts, float d)
        {
            var result = new Vector2[pts.Length];
            for (int i = 0; i < pts.Length; i++)
            {
                Vector2 nPrev = i > 0 ? LeftNormal(pts[i - 1], pts[i]) : Vector2.zero;
                Vector2 nNext = i < pts.Length - 1 ? LeftNormal(pts[i], pts[i + 1]) : Vector2.zero;
                Vector2 n = nPrev + nNext;
                if (n.sqrMagnitude < 1e-8f) n = nPrev.sqrMagnitude > 0f ? nPrev : nNext;
                n.Normalize();
                Vector2 seg = nNext.sqrMagnitude > 0f ? nNext : nPrev;
                float miter = Mathf.Clamp(1f / Mathf.Max(Vector2.Dot(n, seg), 0.3f), 1f, 3f); // keep sharp corners bounded
                result[i] = pts[i] + n * (d * miter);
            }
            return result;
        }

        private static Vector2 LeftNormal(Vector2 a, Vector2 b)
        {
            Vector2 t = b - a;
            if (t.sqrMagnitude < 1e-10f) return Vector2.zero;
            t.Normalize();
            return new Vector2(-t.y, t.x);
        }

        private static Material Pick(Material assigned, Color fallback, string name) =>
            assigned != null ? assigned : CreateLitMaterial(fallback, name);

        private static Renderer CreateDisc(string name, Transform parent, Vector3 localPos, float radius, Material material)
        {
            var go = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            go.name = name;
            RemoveCollider(go);
            go.transform.SetParent(parent, false);
            go.transform.localPosition = localPos;
            go.transform.localScale = new Vector3(radius * 0.5f, radius * 2f, radius * 2f);
            var r = go.GetComponent<Renderer>();
            r.sharedMaterial = material;
            r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            return r;
        }

        private static void CreateMeshObject(string name, Transform parent, Mesh mesh, Material material, bool receiveShadows)
        {
            var go = new GameObject(name, typeof(MeshFilter), typeof(MeshRenderer));
            go.transform.SetParent(parent, false);
            go.GetComponent<MeshFilter>().sharedMesh = mesh;
            var r = go.GetComponent<MeshRenderer>();
            r.sharedMaterial = material;
            r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            r.receiveShadows = receiveShadows;
        }

        /// <summary>Small flat-mesh builder (all faces point up, +Y).</summary>
        private sealed class MeshBuilder
        {
            private readonly List<Vector3> _v = new List<Vector3>();
            private readonly List<int> _t = new List<int>();

            /// <summary>Adds a triangle facing up whatever the order of the corners.</summary>
            public void Tri(Vector3 a, Vector3 b, Vector3 c)
            {
                int i = _v.Count;
                _v.Add(a);
                // Clockwise seen from above = front face in Unity.
                float cross = (b.x - a.x) * (c.z - a.z) - (c.x - a.x) * (b.z - a.z);
                if (cross <= 0f) { _v.Add(b); _v.Add(c); } else { _v.Add(c); _v.Add(b); }
                _t.Add(i); _t.Add(i + 1); _t.Add(i + 2);
            }

            public void Quad(Vector3 a, Vector3 b, Vector3 c, Vector3 d)
            {
                Tri(a, b, c);
                Tri(a, c, d);
            }

            /// <summary>Band between two offsets of a SUMO polyline (left/right in metres, positive = left).</summary>
            public void Ribbon(Vector2[] shape, Vector2 origin, float left, float rightOffset, float y)
            {
                var l = Offset(shape, left);
                var r = Offset(shape, rightOffset);
                for (int i = 0; i < shape.Length - 1; i++)
                    Quad(SumoCoordinates.ToUnity(l[i], origin, y), SumoCoordinates.ToUnity(l[i + 1], origin, y),
                         SumoCoordinates.ToUnity(r[i + 1], origin, y), SumoCoordinates.ToUnity(r[i], origin, y));
            }

            /// <summary>Filled simple polygon (ear clipping; works for concave junction shapes).</summary>
            public void Polygon(Vector2[] shape, Vector2 origin, float y)
            {
                var pts = new List<Vector2>(shape);
                if (pts.Count > 3 && (pts[0] - pts[pts.Count - 1]).sqrMagnitude < 1e-6f) pts.RemoveAt(pts.Count - 1);
                float area = 0f;
                for (int i = 0; i < pts.Count; i++)
                {
                    Vector2 p = pts[i], q = pts[(i + 1) % pts.Count];
                    area += p.x * q.y - q.x * p.y;
                }
                if (area < 0f) pts.Reverse(); // counter-clockwise in SUMO x/y

                int guard = pts.Count * pts.Count;
                while (pts.Count > 3 && guard-- > 0)
                {
                    bool clipped = false;
                    for (int i = 0; i < pts.Count; i++)
                    {
                        Vector2 a = pts[(i + pts.Count - 1) % pts.Count], b = pts[i], c = pts[(i + 1) % pts.Count];
                        if (Cross(b - a, c - b) <= 1e-6f) continue; // reflex corner
                        bool inside = false;
                        foreach (var p in pts)
                            if (p != a && p != b && p != c && InTriangle(p, a, b, c)) { inside = true; break; }
                        if (inside) continue;
                        Tri(SumoCoordinates.ToUnity(a, origin, y), SumoCoordinates.ToUnity(b, origin, y), SumoCoordinates.ToUnity(c, origin, y));
                        pts.RemoveAt(i);
                        clipped = true;
                        break;
                    }
                    if (!clipped) break; // degenerate shape: leave the rest unfilled
                }
                if (pts.Count == 3)
                    Tri(SumoCoordinates.ToUnity(pts[0], origin, y), SumoCoordinates.ToUnity(pts[1], origin, y), SumoCoordinates.ToUnity(pts[2], origin, y));
            }

            private static float Cross(Vector2 u, Vector2 v) => u.x * v.y - u.y * v.x;

            private static bool InTriangle(Vector2 p, Vector2 a, Vector2 b, Vector2 c) =>
                Cross(b - a, p - a) >= 0f && Cross(c - b, p - b) >= 0f && Cross(a - c, p - c) >= 0f;

            public Mesh ToMesh(string name, HideFlags flags = HideFlags.None)
            {
                var mesh = new Mesh { name = name, indexFormat = UnityEngine.Rendering.IndexFormat.UInt32, hideFlags = flags };
                mesh.SetVertices(_v);
                mesh.SetTriangles(_t, 0);
                var normals = new Vector3[_v.Count];
                for (int i = 0; i < normals.Length; i++) normals[i] = Vector3.up;
                mesh.normals = normals;
                mesh.RecalculateBounds();
                return mesh;
            }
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

        private static LineRenderer CreateLine(string name, Transform parent, Material material, Color color, float width,
                                               float dashPeriod = 0f)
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
            if (dashPeriod > 0f)
            {
                // Tile mode repeats the texture once per (width / textureScale.x) metres: one dash + gap per period.
                lr.textureMode = LineTextureMode.Tile;
                lr.textureScale = new Vector2(width / dashPeriod, 1f);
            }
            lr.numCapVertices = dashPeriod > 0f ? 0 : 2;
            lr.numCornerVertices = 2;
            lr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            lr.receiveShadows = false;
            return lr;
        }
    }
}
