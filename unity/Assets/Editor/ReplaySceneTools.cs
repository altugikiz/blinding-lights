// Editor tools for the replay skeleton (menu "Blinding Lights"):
//  - Build Replay Scene             → (re)creates Assets/Scenes/ReplayScene.unity with the network baked in
//  - Rebuild Network In Scene       → rebuilds the scene's network (lanes, junctions, signal heads) from
//                                     ../replay/network, e.g. after the network export changes
//  - Set Up Models                  → import settings for the Kenney / tram models, materials and
//                                     Assets/Models/ReplayModelSet.asset (vehicles, signals, ground)
//  - Render Preview Screenshot      → renders Docs/screenshot.png from an edit-mode preview
// Static methods also run headless:
//   Unity.exe -batchmode -projectPath unity -executeMethod BlindingLights.Replay.EditorTools.ReplaySceneTools.BuildScene -quit
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.UIElements;

namespace BlindingLights.Replay.EditorTools
{
    public static class ReplaySceneTools
    {
        public const string ScenePath = "Assets/Scenes/ReplayScene.unity";
        public const string MaterialFolder = "Assets/Materials";
        public const string ScreenshotPath = "Docs/screenshot.png"; // relative to the project folder
        public const string ModelFolder = "Assets/Models";
        public const string ModelSetPath = ModelFolder + "/ReplayModelSet.asset";
        public const string TramModelPath = ModelFolder + "/Tram/tram.fbx";
        private const string CarKit = "Assets/ThirdParty/Kenney/CarKit/Models/";
        private const string CityKit = "Assets/ThirdParty/Kenney/CityKitRoads/Models/";
        // Passenger models: ordinary cars only (no police, delivery or fire truck, which could be read as special vehicles).
        private static readonly string[] PassengerModels =
            { "sedan", "sedan-sports", "hatchback-sports", "suv", "suv-luxury", "taxi", "van", "truck" };

        // ------------------------------------------------------------------ materials

        /// <summary>Creates the placeholder material assets once (kept as assets so they can be edited).</summary>
        public static void EnsureMaterials(ReplayPlayer player)
        {
            Directory.CreateDirectory(MaterialFolder);
            player.lineMaterial = LoadOrCreate("ReplayLine", "Sprites/Default", Color.white);
            player.signalMaterial = LoadOrCreate("SignalHead", "Unlit/Color", Color.gray);
            if (player.signalMaterial.shader.name != "Unlit/Color")
            {
                // Lamps and ground marks are unlit so a lit state stays bright from every side.
                player.signalMaterial.shader = Shader.Find("Unlit/Color");
                EditorUtility.SetDirty(player.signalMaterial);
            }
            player.passengerMaterial = LoadOrCreate("Vehicle_Passenger", "Standard", ReplayVisuals.PassengerColor);
            player.tramMaterial = LoadOrCreate("Vehicle_Tram", "Standard", ReplayVisuals.TramColor);
            player.emergencyMaterial = LoadOrCreate("Vehicle_Emergency", "Standard", ReplayVisuals.EmergencyColor);
        }

        private static Material LoadOrCreate(string name, string shaderName, Color color, Texture texture = null,
                                             float smoothness = 0.1f, bool instancing = false)
        {
            string path = $"{MaterialFolder}/{name}.mat";
            var mat = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (mat != null) return mat;
            mat = new Material(Shader.Find(shaderName)) { color = color, mainTexture = texture, enableInstancing = instancing };
            if (mat.HasProperty("_Glossiness")) mat.SetFloat("_Glossiness", smoothness);
            AssetDatabase.CreateAsset(mat, path);
            return mat;
        }

        // ------------------------------------------------------------------ models

        [MenuItem("Blinding Lights/Set Up Models")]
        public static void SetUpModelsMenu()
        {
            var player = Object.FindAnyObjectByType<ReplayPlayer>();
            var set = EnsureModels(player);
            if (player != null) EditorSceneManager.MarkSceneDirty(player.gameObject.scene);
            Selection.activeObject = set;
        }

        /// <summary>
        /// Import settings (readable meshes for merging, no rig, no lights/cameras), materials and the model set.
        /// Existing assets are kept; empty fields of the model set are filled.
        /// </summary>
        public static ReplayModelSet EnsureModels(ReplayPlayer player)
        {
            Directory.CreateDirectory(ModelFolder);
            Directory.CreateDirectory(MaterialFolder);
            foreach (string name in PassengerModels) ConfigureModel(CarKit + name + ".fbx");
            ConfigureModel(CarKit + "ambulance.fbx");
            ConfigureModel(CityKit + "traffic-light-object-vertical.fbx");
            ConfigureModel(CityKit + "light-curved.fbx");
            if (File.Exists(TramModelPath)) ConfigureModel(TramModelPath);

            var set = AssetDatabase.LoadAssetAtPath<ReplayModelSet>(ModelSetPath);
            if (set == null)
            {
                set = ScriptableObject.CreateInstance<ReplayModelSet>();
                AssetDatabase.CreateAsset(set, ModelSetPath);
            }

            if (set.passengerModels == null || set.passengerModels.Length == 0)
                set.passengerModels = System.Array.ConvertAll(PassengerModels, n => AssetDatabase.LoadAssetAtPath<GameObject>(CarKit + n + ".fbx"));
            if (set.emergencyModel == null) set.emergencyModel = AssetDatabase.LoadAssetAtPath<GameObject>(CarKit + "ambulance.fbx");
            if (set.tramModel == null) set.tramModel = AssetDatabase.LoadAssetAtPath<GameObject>(TramModelPath);
            if (set.signalHousing == null)
                set.signalHousing = AssetDatabase.LoadAssetAtPath<GameObject>(CityKit + "traffic-light-object-vertical.fbx");

            var carMap = AssetDatabase.LoadAssetAtPath<Texture2D>(CarKit + "Textures/colormap.png");
            var cityMap = AssetDatabase.LoadAssetAtPath<Texture2D>(CityKit + "Textures/colormap.png");
            if (set.vehicleMaterial == null) set.vehicleMaterial = LoadOrCreate("Vehicle_Kenney", "Standard", Color.white, carMap, 0.25f, true);
            if (set.signalHousingMaterial == null) set.signalHousingMaterial = LoadOrCreate("SignalHousing", "Standard", Color.white, cityMap, 0.2f);
            if (set.lensOffMaterial == null) set.lensOffMaterial = LoadOrCreate("SignalLensOff", "Standard", ReplayVisuals.LensOffColor, null, 0.6f);
            if (set.poleMaterial == null) set.poleMaterial = LoadOrCreate("SignalPole", "Standard", ReplayVisuals.PoleColor, null, 0.3f);
            if (set.roadMaterial == null) set.roadMaterial = LoadOrCreate("Road", "Standard", ReplayVisuals.AsphaltColor, null, 0.05f);
            if (set.tramBedMaterial == null) set.tramBedMaterial = LoadOrCreate("TramBed", "Standard", ReplayVisuals.TramBedColor, null, 0.05f);
            if (set.railMaterial == null) set.railMaterial = LoadOrCreate("Rail", "Standard", ReplayVisuals.RailColor, null, 0.7f);
            if (set.groundMaterial == null) set.groundMaterial = LoadOrCreate("Ground", "Standard", ReplayVisuals.GroundColor, null, 0f);
            foreach (var flat in new[] { set.roadMaterial, set.tramBedMaterial, set.groundMaterial }) MakeMatte(flat);
            if (set.streetLamp == null) set.streetLamp = AssetDatabase.LoadAssetAtPath<GameObject>(CityKit + "light-curved.fbx");
            if (set.decorationMaterial == null) set.decorationMaterial = LoadOrCreate("Decoration", "Standard", Color.white, cityMap, 0.2f);
            if (set.dashMaterial == null) set.dashMaterial = LoadOrCreate("LaneDash", "Sprites/Default", Color.white, EnsureDashTexture());

            EditorUtility.SetDirty(set);
            AssetDatabase.SaveAssets();
            if (player != null && player.models != set)
            {
                player.models = set;
                EditorUtility.SetDirty(player);
            }
            return set;
        }

        /// <summary>No highlights or reflections: large flat ground surfaces would glare at low sun angles.</summary>
        private static void MakeMatte(Material m)
        {
            m.SetFloat("_SpecularHighlights", 0f);
            m.SetFloat("_GlossyReflections", 0f);
            m.EnableKeyword("_SPECULARHIGHLIGHTS_OFF");
            m.EnableKeyword("_GLOSSYREFLECTIONS_OFF");
            EditorUtility.SetDirty(m);
        }

        private static void ConfigureModel(string path)
        {
            if (!(AssetImporter.GetAtPath(path) is ModelImporter importer)) return;
            bool changed = !importer.isReadable || importer.animationType != ModelImporterAnimationType.None ||
                           importer.importLights || importer.importCameras || importer.importAnimation;
            if (!changed) return;
            importer.isReadable = true;        // meshes are merged per vehicle at load time (VehicleMeshBuilder)
            importer.animationType = ModelImporterAnimationType.None;
            importer.importAnimation = false;
            importer.importLights = false;
            importer.importCameras = false;
            importer.SaveAndReimport();
        }

        /// <summary>8 × 1 texture: 3 opaque pixels (dash), 5 clear (gap). Used with LineTextureMode.Tile.</summary>
        private static Texture2D EnsureDashTexture()
        {
            string path = MaterialFolder + "/LaneDash.png";
            if (!File.Exists(path))
            {
                var tex = new Texture2D(8, 1, TextureFormat.RGBA32, false);
                for (int x = 0; x < 8; x++) tex.SetPixel(x, 0, x < 3 ? Color.white : new Color(1f, 1f, 1f, 0f));
                File.WriteAllBytes(path, tex.EncodeToPNG());
                Object.DestroyImmediate(tex);
                AssetDatabase.ImportAsset(path);
                var importer = (TextureImporter)AssetImporter.GetAtPath(path);
                importer.wrapMode = TextureWrapMode.Repeat;
                importer.filterMode = FilterMode.Bilinear;
                importer.mipmapEnabled = false;
                importer.alphaIsTransparency = true;
                importer.textureCompression = TextureImporterCompression.Uncompressed;
                importer.SaveAndReimport();
            }
            return AssetDatabase.LoadAssetAtPath<Texture2D>(path);
        }

        // ------------------------------------------------------------------ scene

        [MenuItem("Blinding Lights/Build Replay Scene")]
        public static void BuildScene()
        {
            Directory.CreateDirectory("Assets/Scenes");
            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);

            var lightGo = new GameObject("Directional Light");
            var light = lightGo.AddComponent<Light>();
            light.type = LightType.Directional;
            light.intensity = 0.95f;
            light.color = new Color(1f, 0.97f, 0.9f);
            light.shadows = LightShadows.Soft;
            light.shadowStrength = 0.6f;
            lightGo.transform.rotation = Quaternion.Euler(50f, -30f, 0f);
            ApplyEnvironment();

            var player = new GameObject("ReplayPlayer").AddComponent<ReplayPlayer>();
            EnsureMaterials(player);
            EnsureModels(player);
            if (!BakeNetwork(player)) return;

            var camGo = new GameObject("Main Camera") { tag = "MainCamera" };
            var cam = camGo.AddComponent<Camera>();
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = SkyColor;
            cam.nearClipPlane = 0.5f;
            cam.farClipPlane = 5000f;
            camGo.AddComponent<AudioListener>();
            var controller = camGo.AddComponent<ReplayCameraController>();
            controller.player = player;
            controller.Frame(true); // start view on the junction, also visible in edit mode
            CreateHud(player, controller);

            EditorSceneManager.SaveScene(scene, ScenePath);
            AssetDatabase.SaveAssets();
            EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene(ScenePath, true) };
            Debug.Log("[Replay] Scene written to " + ScenePath);
        }

        [MenuItem("Blinding Lights/Rebuild Network In Scene")]
        public static void RebuildNetworkInScene()
        {
            var player = Object.FindAnyObjectByType<ReplayPlayer>();
            if (player == null)
            {
                Debug.LogError("[Replay] No ReplayPlayer in the open scene. Use Blinding Lights → Build Replay Scene.");
                return;
            }
            EnsureMaterials(player);
            EnsureModels(player);
            if (BakeNetwork(player)) EditorSceneManager.MarkSceneDirty(player.gameObject.scene);
        }

        /// <summary>Replaces the player's network view with one built from its network folder.</summary>
        public static bool BakeNetwork(ReplayPlayer player)
        {
            player.ClearGenerated();
            NetworkData net;
            try { net = player.LoadNetworkData(); }
            catch (System.Exception e)
            {
                Debug.LogError("[Replay] Could not read the network folder: " + e.Message);
                return false;
            }
            if (player.networkView != null) Undo.DestroyObjectImmediate(player.networkView.gameObject);
            player.networkView = ReplayNetworkView.Build(net, net.Origin, player.transform, player.lineMaterial, player.signalMaterial,
                                                         player.models);
            Undo.RegisterCreatedObjectUndo(player.networkView.gameObject, "Rebuild network");
            EditorUtility.SetDirty(player);
            Debug.Log($"[Replay] Network baked: {net.Lanes.Count} lanes, {net.Junctions.Count} junctions, " +
                      $"{player.networkView.signalHeads.Length} signal heads (net_sha256 {net.NetSha256.Substring(0, 12)}…).");
            return true;
        }

        /// <summary>The on-screen panel: UIDocument with the panel settings and style sheet in Assets/UI.</summary>
        private static void CreateHud(ReplayPlayer player, ReplayCameraController controller)
        {
            const string settingsPath = "Assets/UI/ReplayPanelSettings.asset";
            var settings = AssetDatabase.LoadAssetAtPath<PanelSettings>(settingsPath);
            if (settings == null)
            {
                settings = ScriptableObject.CreateInstance<PanelSettings>();
                settings.themeStyleSheet = AssetDatabase.LoadAssetAtPath<ThemeStyleSheet>("Assets/UI/ReplayTheme.tss");
                settings.scaleMode = PanelScaleMode.ScaleWithScreenSize;
                settings.screenMatchMode = PanelScreenMatchMode.Expand;
                settings.referenceResolution = new Vector2Int(1920, 1080);
                AssetDatabase.CreateAsset(settings, settingsPath);
            }
            var go = new GameObject("ReplayHud");
            go.AddComponent<UIDocument>().panelSettings = settings;
            var hud = go.AddComponent<ReplayHud>();
            hud.player = player;
            hud.cameraController = controller;
            hud.styleSheet = AssetDatabase.LoadAssetAtPath<StyleSheet>("Assets/UI/ReplayHud.uss");
            controller.hud = hud;
        }

        public static readonly Color SkyColor = new Color(0.62f, 0.70f, 0.78f);

        /// <summary>Ambient light and distance fog that fades the ground plane into the background colour.</summary>
        public static void ApplyEnvironment()
        {
            RenderSettings.ambientMode = UnityEngine.Rendering.AmbientMode.Trilight;
            RenderSettings.ambientSkyColor = new Color(0.46f, 0.50f, 0.56f);
            RenderSettings.ambientEquatorColor = new Color(0.36f, 0.38f, 0.39f);
            RenderSettings.ambientGroundColor = new Color(0.20f, 0.20f, 0.19f);
            RenderSettings.fog = true;
            RenderSettings.fogMode = FogMode.Linear;
            RenderSettings.fogColor = SkyColor;
            RenderSettings.fogStartDistance = 700f;
            RenderSettings.fogEndDistance = 2600f;
        }

        // ------------------------------------------------------------------ screenshot

        [MenuItem("Blinding Lights/Render Preview Screenshot")]
        public static void RenderScreenshot() => RenderScreenshotAt(ScreenshotTime());

        /// <summary>Command-line entry: optional "-replayTime &lt;seconds&gt;" argument.</summary>
        private static float ScreenshotTime()
        {
            string[] args = System.Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
                if (args[i] == "-replayTime" && float.TryParse(args[i + 1], System.Globalization.NumberStyles.Float,
                        System.Globalization.CultureInfo.InvariantCulture, out float t))
                    return t;
            return 420f; // a tram is at the stop line in normal_1x_RL (events.csv: tram_stopline t=416)
        }

        public static void RenderScreenshotAt(float time)
        {
            if (!File.Exists(ScenePath)) BuildScene();
            EditorSceneManager.OpenScene(ScenePath, OpenSceneMode.Single);

            var player = Object.FindAnyObjectByType<ReplayPlayer>();
            var controller = Object.FindAnyObjectByType<ReplayCameraController>();
            if (player == null || controller == null)
            {
                Debug.LogError("[Replay] ReplayScene has no ReplayPlayer / ReplayCameraController. Run Build Replay Scene.");
                return;
            }
            if (!player.Load(player.replayFolder))
            {
                Debug.LogError("[Replay] Screenshot aborted: " + player.LastError);
                return;
            }
            player.SetTime(time);
            controller.Frame(true);

            var cam = controller.GetComponent<Camera>();
            const int width = 1600, height = 1000;
            var rt = new RenderTexture(width, height, 24) { antiAliasing = 4 };
            var previous = RenderTexture.active;
            cam.targetTexture = rt;
            cam.Render();
            RenderTexture.active = rt;
            var tex = new Texture2D(width, height, TextureFormat.RGB24, false);
            tex.ReadPixels(new Rect(0, 0, width, height), 0, 0);
            tex.Apply();
            cam.targetTexture = null;
            RenderTexture.active = previous;

            Directory.CreateDirectory(Path.GetDirectoryName(ScreenshotPath));
            File.WriteAllBytes(ScreenshotPath, tex.EncodeToPNG());
            Object.DestroyImmediate(tex);
            rt.Release();
            Object.DestroyImmediate(rt);

            player.ClearGenerated(); // preview objects are DontSave; the scene file is not changed
            Debug.Log($"[Replay] Screenshot at t={time} s written to {ScreenshotPath}");
        }
    }

    /// <summary>
    /// Edit-mode preview objects are DontSave and live only in memory. They are removed before Play
    /// mode, before a script reload (which would orphan them) and when a scene closes.
    /// </summary>
    [InitializeOnLoad]
    public static class ReplayPreviewCleanup
    {
        static ReplayPreviewCleanup()
        {
            EditorApplication.playModeStateChanged += state =>
            {
                if (state == PlayModeStateChange.ExitingEditMode) ClearAll();
            };
            AssemblyReloadEvents.beforeAssemblyReload += ClearAll;
            EditorSceneManager.sceneClosing += (scene, removing) => ClearAll();
            EditorApplication.delayCall += SweepOrphans;
        }

        public static void ClearAll()
        {
            if (EditorApplication.isPlaying) return;
            foreach (var p in Object.FindObjectsByType<ReplayPlayer>(FindObjectsInactive.Include, FindObjectsSortMode.None))
                p.ClearGenerated();
            SweepOrphans();
        }

        /// <summary>Removes preview roots left behind (for example after a crash during a preview).</summary>
        private static void SweepOrphans()
        {
            if (EditorApplication.isPlaying) return;
            foreach (var t in Resources.FindObjectsOfTypeAll<Transform>())
            {
                if (t == null || t.parent == null || t.hideFlags != HideFlags.DontSave) continue;
                if (t.name == "Vehicles (edit-mode preview)" || t.name == "Network (temporary)")
                    Object.DestroyImmediate(t.gameObject);
            }
        }
    }

    [CustomEditor(typeof(ReplayPlayer))]
    public class ReplayPlayerEditor : Editor
    {
        public override void OnInspectorGUI()
        {
            DrawDefaultInspector();
            var player = (ReplayPlayer)target;

            EditorGUILayout.Space();
            if (GUILayout.Button("Browse replay folder…")) BrowseReplayFolder(player);

            EditorGUILayout.Space();
            EditorGUILayout.LabelField("Scene network", EditorStyles.boldLabel);
            if (GUILayout.Button("Rebuild network in scene")) ReplaySceneTools.RebuildNetworkInScene();

            EditorGUILayout.Space();
            EditorGUILayout.LabelField(Application.isPlaying ? "Playback" : "Edit-mode preview (not saved in the scene)", EditorStyles.boldLabel);
            using (new EditorGUILayout.HorizontalScope())
            {
                if (GUILayout.Button(Application.isPlaying ? "Reload" : "Load preview"))
                {
                    player.Load(player.replayFolder);
                    SceneView.RepaintAll();
                }
                using (new EditorGUI.DisabledScope(player.Data == null))
                    if (GUILayout.Button("Clear preview"))
                    {
                        player.ClearGenerated();
                        SceneView.RepaintAll();
                    }
            }

            if (player.Data != null)
            {
                EditorGUILayout.LabelField($"{player.Data.Scenario} / {player.Data.ControllerName}");
                float t = EditorGUILayout.Slider("Time (s)", player.CurrentTime, player.Data.T0, player.Data.T1);
                if (!Mathf.Approximately(t, player.CurrentTime))
                {
                    player.SetTime(t);
                    SceneView.RepaintAll();
                }
            }
            if (player.LastError != null) EditorGUILayout.HelpBox(player.LastError, MessageType.Error);
        }

        private static void BrowseReplayFolder(ReplayPlayer player)
        {
            string start = ReplayPlayer.ResolvePath(player.demoRoot);
            string picked = EditorUtility.OpenFolderPanel("Choose a replay folder (contains manifest.json)", start, "");
            if (string.IsNullOrEmpty(picked)) return;
            if (!File.Exists(Path.Combine(picked, "manifest.json")))
            {
                EditorUtility.DisplayDialog("Not a replay folder", "The folder has no manifest.json.", "OK");
                return;
            }
            Undo.RecordObject(player, "Set replay folder");
            player.replayFolder = MakeProjectRelative(picked);
            EditorUtility.SetDirty(player);
        }

        /// <summary>Stores paths relative to the project folder so the scene works on any clone.</summary>
        private static string MakeProjectRelative(string absolute)
        {
            string projectRoot = Path.GetFullPath(Path.Combine(Application.dataPath, ".."));
            return Path.GetRelativePath(projectRoot, absolute).Replace('\\', '/');
        }
    }
}
