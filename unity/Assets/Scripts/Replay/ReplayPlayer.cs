// Loads one replay folder plus the shared network folder and plays it back:
// lanes as lines, vehicles as boxes (trams and emergency vehicles in their own colours),
// one coloured sphere per TLS link. Time is continuous; positions between the 1 s samples
// are interpolated along the lane shape (replay/README.md), never straight across a curve.
using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

namespace BlindingLights.Replay
{
    public partial class ReplayPlayer : MonoBehaviour
    {
        [Header("Data (relative paths are resolved from the Unity project folder)")]
        [Tooltip("One replay folder (contains manifest.json, vehicles.csv.gz, signals.csv.gz, events.csv).")]
        public string replayFolder = "../replay/demo/normal_1x_RL";
        [Tooltip("Shared network folder (network.json, tls_links.json, phases.json).")]
        public string networkFolder = "../replay/network";
        [Tooltip("Folder scanned for replay folders to offer in the in-game demo list.")]
        public string demoRoot = "../replay/demo";

        [Header("Playback")]
        public bool loadOnStart = true;
        public bool playOnLoad = true;
        [Tooltip("Simulation seconds per real second.")]
        public float playbackSpeed = 5f;

        [Header("Vehicle placement")]
        [Tooltip("SUMO TraCI vehicle.getPosition / getLanePosition give the FRONT bumper. When on, each box " +
                 "is moved back by half its length along its heading so the box covers the vehicle body.")]
        public bool positionIsFrontBumper = true;

        public NetworkData Network { get; private set; }
        public ReplayData Data { get; private set; }
        public float CurrentTime { get; private set; }
        public bool IsPlaying { get; set; }
        public string LastError { get; private set; }

        private Transform _generated;
        private Transform _vehicleRoot;
        private Renderer[] _signalHeads;
        private readonly Dictionary<string, GameObject> _active = new Dictionary<string, GameObject>(StringComparer.Ordinal);
        private readonly Dictionary<VehicleKind, Stack<GameObject>> _pool = new Dictionary<VehicleKind, Stack<GameObject>>();
        private readonly Dictionary<VehicleKind, Material> _vehicleMaterials = new Dictionary<VehicleKind, Material>();
        private readonly HashSet<string> _seen = new HashSet<string>(StringComparer.Ordinal);
        private readonly List<string> _toRelease = new List<string>();
        private string _lastSignalState;

        // ------------------------------------------------------------------ lifecycle

        private void Start()
        {
            if (Application.isPlaying && loadOnStart) Load(replayFolder);
        }

        private void Update()
        {
            if (!Application.isPlaying || Data == null) return;
            if (IsPlaying)
            {
                float t = CurrentTime + Time.deltaTime * playbackSpeed;
                if (t >= Data.T1) { t = Data.T1; IsPlaying = false; }
                SetTime(t);
            }
        }

        /// <summary>Resolves a path relative to the Unity project folder (the parent of Assets/).</summary>
        public static string ResolvePath(string path)
        {
            if (string.IsNullOrEmpty(path)) return path;
            if (Path.IsPathRooted(path)) return Path.GetFullPath(path);
            string projectRoot = Path.GetFullPath(Path.Combine(Application.dataPath, ".."));
            return Path.GetFullPath(Path.Combine(projectRoot, path));
        }

        /// <summary>Loads (or reloads) a replay folder and rebuilds the scene. Returns false on error.</summary>
        public bool Load(string folder)
        {
            LastError = null;
            try
            {
                string netPath = ResolvePath(networkFolder);
                if (Network == null || Network.FolderPath != netPath) Network = ReplayLoader.LoadNetwork(netPath);

                Data = ReplayLoader.LoadReplay(ResolvePath(folder));
                replayFolder = folder;

                if ((Data.Origin - Network.Origin).sqrMagnitude > 1e-4f)
                    Debug.LogWarning($"[Replay] manifest origin {Data.Origin} differs from network origin {Network.Origin}; using the manifest origin.");

                RebuildScene();
                SetTime(Data.T0);
                IsPlaying = Application.isPlaying && playOnLoad;
                Debug.Log($"[Replay] Loaded {Data.Scenario} / {Data.ControllerName}: t={Data.T0}..{Data.T1}, " +
                          $"{Data.Events.Count} events, integrity {(Data.IntegrityOk ? "OK" : "FAILED")}.");
                return true;
            }
            catch (Exception e)
            {
                LastError = e.Message;
                Debug.LogError($"[Replay] Could not load '{folder}': {e}");
                Data = null;
                return false;
            }
        }

        /// <summary>Removes all generated objects (also used by the editor screenshot tool).</summary>
        public void ClearScene()
        {
            if (_generated != null) DestroyGenerated(_generated.gameObject);
            _generated = null;
            _vehicleRoot = null;
            _signalHeads = null;
            _active.Clear();
            _pool.Clear();
            _lastSignalState = null;
        }

        private void RebuildScene()
        {
            ClearScene();
            _generated = new GameObject("Generated (runtime)").transform;
            _generated.SetParent(transform, false);
            _generated.gameObject.hideFlags = HideFlags.DontSave; // never saved into the scene file

            ReplayVisuals.BuildNetwork(Network, Data.Origin, _generated);
            _signalHeads = ReplayVisuals.BuildSignalHeads(Network, Data.Origin, _generated);

            _vehicleRoot = new GameObject("Vehicles").transform;
            _vehicleRoot.SetParent(_generated, false);
        }

        // ------------------------------------------------------------------ time

        /// <summary>Shows the scene at simulation time <paramref name="t"/> (seconds, clamped).</summary>
        public void SetTime(float t)
        {
            if (Data == null) return;
            CurrentTime = Mathf.Clamp(t, Data.T0, Data.T1);
            int k = Mathf.Clamp(Mathf.FloorToInt(CurrentTime) - Data.T0, 0, Data.FrameCount - 1);
            float alpha = CurrentTime - (k + Data.T0);
            UpdateVehicles(k, alpha);
            UpdateSignals(k);
        }

        // ------------------------------------------------------------------ vehicles

        private void UpdateVehicles(int k, float alpha)
        {
            _seen.Clear();
            var frame = Data.Frames[k];
            bool hasNext = k + 1 < Data.FrameCount;
            var nextIndex = hasNext ? Data.FrameIndex[k + 1] : null;

            for (int i = 0; i < frame.Length; i++)
            {
                VehicleSample a = frame[i];
                VehicleSample? b = null;
                if (hasNext && alpha > 0f && nextIndex.TryGetValue(a.Id, out int j)) b = Data.Frames[k + 1][j];

                Vector2 front = InterpolatePosition(a, b, alpha);
                float angle = b.HasValue ? Mathf.LerpAngle(a.AngleDeg, b.Value.AngleDeg, alpha) : a.AngleDeg;

                Quaternion rot = SumoCoordinates.HeadingToRotation(angle);
                float height = ReplayVisuals.VehicleHeight(a.Kind);
                Vector3 pos = SumoCoordinates.ToUnity(front, Data.Origin, height * 0.5f);
                if (positionIsFrontBumper) pos -= rot * Vector3.forward * (a.LengthM * 0.5f);

                GameObject go = GetVehicle(a);
                go.transform.SetPositionAndRotation(pos, rot);
                go.transform.localScale = new Vector3(Mathf.Max(a.WidthM, 0.1f), height, Mathf.Max(a.LengthM, 0.1f));
                _seen.Add(a.Id);
            }

            _toRelease.Clear();
            foreach (var kv in _active)
                if (!_seen.Contains(kv.Key)) _toRelease.Add(kv.Key);
            foreach (string id in _toRelease) ReleaseVehicle(id);
        }

        /// <summary>
        /// Front-bumper position between sample a (second t) and b (second t+1).
        /// Same lane: interpolate lane position along the lane shape. Consecutive lanes (end of a's lane
        /// touches start of b's lane): walk the remaining distance of a's lane, then into b's lane.
        /// Otherwise (lateral lane change, unknown lane): straight interpolation of the recorded x,y.
        /// </summary>
        private Vector2 InterpolatePosition(VehicleSample a, VehicleSample? bOpt, float alpha)
        {
            if (!bOpt.HasValue || alpha <= 0f) return a.Position;
            VehicleSample b = bOpt.Value;

            if (!Network.Lanes.TryGetValue(a.LaneId, out LaneInfo la) ||
                !Network.Lanes.TryGetValue(b.LaneId, out LaneInfo lb))
                return Vector2.Lerp(a.Position, b.Position, alpha);

            if (ReferenceEquals(la, lb) && b.LanePosM >= a.LanePosM)
                return SumoCoordinates.PointOnLane(la, Mathf.Lerp(a.LanePosM, b.LanePosM, alpha), out _);

            const float contactTolerance = 1.0f; // metres between a's lane end and b's lane start
            if (!ReferenceEquals(la, lb) &&
                Vector2.Distance(SumoCoordinates.LaneEnd(la), SumoCoordinates.LaneStart(lb)) <= contactTolerance)
            {
                float remainingA = Mathf.Max(0f, la.LengthM - a.LanePosM);
                float total = remainingA + b.LanePosM;
                float s = alpha * total;
                return s <= remainingA
                    ? SumoCoordinates.PointOnLane(la, a.LanePosM + s, out _)
                    : SumoCoordinates.PointOnLane(lb, s - remainingA, out _);
            }

            return Vector2.Lerp(a.Position, b.Position, alpha);
        }

        private GameObject GetVehicle(VehicleSample s)
        {
            if (_active.TryGetValue(s.Id, out var go)) return go;

            if (_pool.TryGetValue(s.Kind, out var stack) && stack.Count > 0)
            {
                go = stack.Pop();
                go.SetActive(true);
            }
            else
            {
                go = GameObject.CreatePrimitive(PrimitiveType.Cube);
                ReplayVisuals.RemoveCollider(go);
                go.transform.SetParent(_vehicleRoot, false);
                var r = go.GetComponent<Renderer>();
                if (!_vehicleMaterials.TryGetValue(s.Kind, out var mat))
                    _vehicleMaterials[s.Kind] = mat = ReplayVisuals.NewMaterialLike(r.sharedMaterial, ReplayVisuals.VehicleColor(s.Kind), "Vehicle_" + s.Kind);
                r.sharedMaterial = mat;
            }
            go.name = s.Id;
            _active[s.Id] = go;
            return go;
        }

        private void ReleaseVehicle(string id)
        {
            var go = _active[id];
            _active.Remove(id);
            go.SetActive(false);
            var kind = KindFromMaterial(go);
            if (!_pool.TryGetValue(kind, out var stack)) _pool[kind] = stack = new Stack<GameObject>();
            stack.Push(go);
        }

        private VehicleKind KindFromMaterial(GameObject go)
        {
            var m = go.GetComponent<Renderer>().sharedMaterial;
            foreach (var kv in _vehicleMaterials)
                if (kv.Value == m) return kv.Key;
            return VehicleKind.Unknown;
        }

        // ------------------------------------------------------------------ signals

        private void UpdateSignals(int k)
        {
            if (_signalHeads == null) return;
            SignalSample s = Data.Signals[k];
            string state = s.Present ? s.State : null;
            if (state == _lastSignalState) return;
            _lastSignalState = state;

            if (state != null && state.Length != _signalHeads.Length)
                Debug.LogWarning($"[Replay] t={k + Data.T0}: state string length {state.Length} != {_signalHeads.Length} TLS links.");

            for (int i = 0; i < _signalHeads.Length; i++)
            {
                if (_signalHeads[i] == null) continue;
                Color c = state != null && i < state.Length ? ReplayVisuals.SignalColor(state[i]) : Color.gray;
                _signalHeads[i].sharedMaterial.color = c;
            }
        }

        // ------------------------------------------------------------------ helpers

        /// <summary>Approximate centre of the controlled junction (mean of the TLS stop lines), Unity space.</summary>
        public Vector3 ControlledJunctionCenter()
        {
            if (Network == null || Network.Links.Count == 0 || Data == null) return Vector3.zero;
            Vector2 sum = Vector2.zero;
            foreach (var l in Network.Links) sum += l.StopLine;
            return SumoCoordinates.ToUnity(sum / Network.Links.Count, Data.Origin);
        }

        private static void DestroyGenerated(UnityEngine.Object o)
        {
            if (Application.isPlaying) Destroy(o); else DestroyImmediate(o);
        }

        private void OnDisable()
        {
            // In edit mode, do not leave generated objects behind when the component is disabled.
            if (!Application.isPlaying) ClearScene();
        }
    }
}
