// Loads one replay folder plus the shared network folder and plays it back.
// The static network (lanes, junctions, signal heads) is a ReplayNetworkView saved in the scene;
// this component shows the signal states and moves the vehicles (models from ReplayModelSet, scaled
// to the replay's length and width; plain boxes when no model is set). Positions between the 1 s samples are interpolated along the
// lane shape (ReplayKinematics). Works in Play mode and, for preview, in Edit mode.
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

        [Header("Scene objects")]
        [Tooltip("Network built in the Editor (Blinding Lights → Rebuild Network In Scene). If missing or built " +
                 "from another network, a temporary one is built at load time.")]
        public ReplayNetworkView networkView;
        [Tooltip("Vehicle, signal and ground models (Blinding Lights → Set Up Models). Empty = plain boxes.")]
        public ReplayModelSet models;
        public Material lineMaterial;
        public Material signalMaterial;
        public Material passengerMaterial;
        public Material tramMaterial;
        public Material emergencyMaterial;

        public NetworkData Network { get; private set; }
        public ReplayData Data { get; private set; }
        public float CurrentTime { get; private set; }
        public bool IsPlaying { get; set; }
        public string LastError { get; private set; }

        /// <summary>The network view in use (scene-saved or temporary).</summary>
        public ReplayNetworkView View => _temporaryView != null ? _temporaryView : networkView;

        /// <summary>Signal head renderer per TLS link index.</summary>
        public IReadOnlyList<Renderer> SignalHeads => View != null ? View.signalHeads : Array.Empty<Renderer>();

        private ReplayNetworkView _temporaryView;
        private Transform _vehicleRoot;
        private readonly Dictionary<string, GameObject> _active = new Dictionary<string, GameObject>(StringComparer.Ordinal);
        private readonly Dictionary<GameObject, VehicleLook> _lookOf = new Dictionary<GameObject, VehicleLook>();
        private readonly Dictionary<(VehicleKind, int, float, float), VehicleLook> _looks =
            new Dictionary<(VehicleKind, int, float, float), VehicleLook>();
        private readonly Dictionary<VehicleKind, Material> _runtimeMaterials = new Dictionary<VehicleKind, Material>();
        private readonly HashSet<string> _seen = new HashSet<string>(StringComparer.Ordinal);
        private readonly List<string> _toRelease = new List<string>();
        private string _lastSignalState;
        private bool _signalsShown;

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

        private void OnDisable() => ClearGenerated();

        /// <summary>Resolves a path relative to the Unity project folder (the parent of Assets/).</summary>
        public static string ResolvePath(string path)
        {
            if (string.IsNullOrEmpty(path)) return path;
            if (Path.IsPathRooted(path)) return Path.GetFullPath(path);
            string projectRoot = Path.GetFullPath(Path.Combine(Application.dataPath, ".."));
            return Path.GetFullPath(Path.Combine(projectRoot, path));
        }

        /// <summary>Loads (or reloads) a replay folder. Returns false on error (see <see cref="LastError"/>).</summary>
        public bool Load(string folder)
        {
            LastError = null;
            try
            {
                LoadNetworkData();
                var data = ReplayLoader.LoadReplay(ResolvePath(folder));
                if ((data.Origin - Network.Origin).sqrMagnitude > 1e-4f)
                    Debug.LogWarning($"[Replay] manifest origin {data.Origin} differs from network origin {Network.Origin}; using the manifest origin.");

                ClearGenerated();
                Data = data;
                replayFolder = folder;
                EnsureView();
                CreateVehicleRoot();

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
                return false;
            }
        }

        /// <summary>Reads the network folder (cached while the path does not change).</summary>
        public NetworkData LoadNetworkData()
        {
            string netPath = ResolvePath(networkFolder);
            if (Network == null || Network.FolderPath != netPath) Network = ReplayLoader.LoadNetwork(netPath);
            return Network;
        }

        /// <summary>
        /// Removes what Load() generated: vehicle boxes and a temporary network view. The scene-saved
        /// network view is kept; its signal heads go back to grey.
        /// </summary>
        public void ClearGenerated()
        {
            if (_vehicleRoot != null) DestroyGenerated(_vehicleRoot.gameObject);
            if (_temporaryView != null) DestroyGenerated(_temporaryView.gameObject);
            _vehicleRoot = null;
            _temporaryView = null;
            _active.Clear();
            _lookOf.Clear();
            foreach (var look in _looks.Values) DestroyGenerated(look.Mesh);
            _looks.Clear();
            _lastSignalState = null;
            _signalsShown = false;
            if (networkView != null) networkView.ShowState(null);
            Data = null;
            IsPlaying = false;
        }

        private void EnsureView()
        {
            if (networkView != null && networkView.Matches(Network, Data.Origin)) return;

            Debug.LogWarning(networkView == null
                ? "[Replay] No network view in the scene; building a temporary one. Use Blinding Lights → Rebuild Network In Scene."
                : "[Replay] The scene's network view was built from another network/origin; building a temporary one. " +
                  "Use Blinding Lights → Rebuild Network In Scene.");
            // In Play mode hide the outdated view; in Edit mode leave the scene untouched.
            if (networkView != null && Application.isPlaying) networkView.gameObject.SetActive(false);

            _temporaryView = ReplayNetworkView.Build(Network, Data.Origin, transform,
                lineMaterial != null ? lineMaterial : ReplayVisuals.CreateLineMaterial(),
                signalMaterial != null ? signalMaterial : ReplayVisuals.CreateLitMaterial(Color.gray, "SignalHead"),
                models, "Network (temporary)");
            MarkTemporary(_temporaryView.gameObject);
        }

        private void CreateVehicleRoot()
        {
            _vehicleRoot = new GameObject(Application.isPlaying ? "Vehicles" : "Vehicles (edit-mode preview)").transform;
            _vehicleRoot.SetParent(transform, false);
            MarkTemporary(_vehicleRoot.gameObject);
        }

        /// <summary>Edit-mode objects created by a preview are never saved into the scene file.</summary>
        private static void MarkTemporary(GameObject go)
        {
            if (Application.isPlaying) return;
            foreach (var t in go.GetComponentsInChildren<Transform>(true)) t.gameObject.hideFlags = HideFlags.DontSave;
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

                Vector2 front = ReplayKinematics.Interpolate(Network, a, b, alpha, out _, out float angle);
                Vector2 centre = ReplayKinematics.BoxCentre(front, angle, a.LengthM, positionIsFrontBumper);

                Vector3 pos = SumoCoordinates.ToUnity(centre, Data.Origin);
                Quaternion rot = SumoCoordinates.HeadingToRotation(angle);

                GameObject go = GetVehicle(a);
                go.transform.SetPositionAndRotation(pos, rot);
                _seen.Add(a.Id);
            }

            _toRelease.Clear();
            foreach (var kv in _active)
                if (!_seen.Contains(kv.Key)) _toRelease.Add(kv.Key);
            foreach (string id in _toRelease) ReleaseVehicle(id);
        }

        /// <summary>Mesh and materials shared by all vehicles of one model and size, and their unused objects.</summary>
        private sealed class VehicleLook
        {
            public VehicleKind Kind;
            public Mesh Mesh;
            public Material[] Materials;
            public readonly Stack<GameObject> Free = new Stack<GameObject>();
        }

        private VehicleLook LookFor(VehicleSample s)
        {
            int variant = 0;
            GameObject model = models != null ? models.ModelFor(s.Kind, s.Id, out variant) : null;
            var key = (s.Kind, variant, s.LengthM, s.WidthM);
            if (_looks.TryGetValue(key, out var look)) return look;

            float length = Mathf.Max(s.LengthM, 0.1f), width = Mathf.Max(s.WidthM, 0.1f);
            look = new VehicleLook { Kind = s.Kind };
            if (model != null)
            {
                Material shared = s.Kind == VehicleKind.Tram ? null : models.vehicleMaterial;
                look.Mesh = VehicleMeshBuilder.Build(model, width, length, shared, out look.Materials);
            }
            else
            {
                look.Mesh = VehicleMeshBuilder.BuildBox(width, ReplayVisuals.VehicleHeight(s.Kind), length);
                look.Materials = new[] { VehicleMaterial(s.Kind) };
            }
            return _looks[key] = look;
        }

        private GameObject GetVehicle(VehicleSample s)
        {
            if (_active.TryGetValue(s.Id, out var go)) return go;

            VehicleLook look = LookFor(s);
            if (look.Free.Count > 0)
            {
                go = look.Free.Pop();
                go.SetActive(true);
            }
            else
            {
                go = new GameObject(s.Id, typeof(MeshFilter), typeof(MeshRenderer));
                go.transform.SetParent(_vehicleRoot, false);
                go.GetComponent<MeshFilter>().sharedMesh = look.Mesh;
                go.GetComponent<MeshRenderer>().sharedMaterials = look.Materials;
                MarkTemporary(go);
                _lookOf[go] = look;
            }
            go.name = s.Id;
            _active[s.Id] = go;
            return go;
        }

        private Material VehicleMaterial(VehicleKind kind)
        {
            Material assigned = kind == VehicleKind.Passenger ? passengerMaterial
                : kind == VehicleKind.Tram ? tramMaterial
                : kind == VehicleKind.Emergency ? emergencyMaterial
                : null;
            if (assigned != null) return assigned;
            if (!_runtimeMaterials.TryGetValue(kind, out var m))
                _runtimeMaterials[kind] = m = ReplayVisuals.CreateLitMaterial(ReplayVisuals.VehicleColor(kind), "Vehicle_" + kind);
            return m;
        }

        private void ReleaseVehicle(string id)
        {
            var go = _active[id];
            _active.Remove(id);
            go.SetActive(false);
            _lookOf[go].Free.Push(go);
        }

        /// <summary>Ids of the vehicles of one kind shown right now.</summary>
        public List<string> ActiveVehicleIds(VehicleKind kind)
        {
            var ids = new List<string>();
            foreach (var kv in _active)
                if (_lookOf[kv.Value].Kind == kind) ids.Add(kv.Key);
            ids.Sort(StringComparer.Ordinal);
            return ids;
        }

        /// <summary>Current transform of a vehicle (centre of its box, on the ground), or null if it is not on the network now.</summary>
        public Transform VehicleTransform(string id) => id != null && _active.TryGetValue(id, out var go) ? go.transform : null;

        // ------------------------------------------------------------------ signals

        private void UpdateSignals(int k)
        {
            var view = View;
            if (view == null) return;
            SignalSample s = Data.Signals[k];
            string state = s.Present ? s.State : null;
            if (_signalsShown && state == _lastSignalState) return;
            _lastSignalState = state;
            _signalsShown = true;

            if (state != null && state.Length != view.signalHeads.Length)
                Debug.LogWarning($"[Replay] t={k + Data.T0}: state string length {state.Length} != {view.signalHeads.Length} TLS links.");
            view.ShowState(state);
        }

        // ------------------------------------------------------------------ helpers

        /// <summary>Centre of the controlled junction in Unity space (from the network view).</summary>
        public Vector3 ControlledJunctionCenter() => View != null ? View.junctionCenter : transform.position;

        private static void DestroyGenerated(UnityEngine.Object o) => ReplayVisuals.DestroyObject(o);
    }
}
