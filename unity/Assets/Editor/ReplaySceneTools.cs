// Editor tools for the replay skeleton (menu "Blinding Lights"):
//  - Build Replay Scene             → (re)creates Assets/Scenes/ReplayScene.unity with the network baked in
//  - Rebuild Network In Scene       → rebuilds the scene's network (lanes, junctions, signal heads) from
//                                     ../replay/network, e.g. after the network export changes
//  - Render Preview Screenshot      → renders Docs/screenshot.png from an edit-mode preview
// Static methods also run headless:
//   Unity.exe -batchmode -projectPath unity -executeMethod BlindingLights.Replay.EditorTools.ReplaySceneTools.BuildScene -quit
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace BlindingLights.Replay.EditorTools
{
    public static class ReplaySceneTools
    {
        public const string ScenePath = "Assets/Scenes/ReplayScene.unity";
        public const string MaterialFolder = "Assets/Materials";
        public const string ScreenshotPath = "Docs/screenshot.png"; // relative to the project folder

        // ------------------------------------------------------------------ materials

        /// <summary>Creates the placeholder material assets once (kept as assets so they can be edited).</summary>
        public static void EnsureMaterials(ReplayPlayer player)
        {
            Directory.CreateDirectory(MaterialFolder);
            player.lineMaterial = LoadOrCreate("ReplayLine", "Sprites/Default", Color.white);
            player.signalMaterial = LoadOrCreate("SignalHead", "Standard", Color.gray);
            player.passengerMaterial = LoadOrCreate("Vehicle_Passenger", "Standard", ReplayVisuals.PassengerColor);
            player.tramMaterial = LoadOrCreate("Vehicle_Tram", "Standard", ReplayVisuals.TramColor);
            player.emergencyMaterial = LoadOrCreate("Vehicle_Emergency", "Standard", ReplayVisuals.EmergencyColor);
        }

        private static Material LoadOrCreate(string name, string shaderName, Color color)
        {
            string path = $"{MaterialFolder}/{name}.mat";
            var mat = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (mat != null) return mat;
            mat = new Material(Shader.Find(shaderName)) { color = color };
            AssetDatabase.CreateAsset(mat, path);
            return mat;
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
            light.intensity = 1.1f;
            lightGo.transform.rotation = Quaternion.Euler(50f, -30f, 0f);

            var player = new GameObject("ReplayPlayer").AddComponent<ReplayPlayer>();
            EnsureMaterials(player);
            if (!BakeNetwork(player)) return;

            var camGo = new GameObject("Main Camera") { tag = "MainCamera" };
            var cam = camGo.AddComponent<Camera>();
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = new Color(0.12f, 0.13f, 0.15f);
            cam.nearClipPlane = 0.5f;
            cam.farClipPlane = 5000f;
            camGo.AddComponent<AudioListener>();
            var controller = camGo.AddComponent<ReplayCameraController>();
            controller.player = player;
            controller.Frame(true); // start view on the junction, also visible in edit mode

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
            player.networkView = ReplayNetworkView.Build(net, net.Origin, player.transform, player.lineMaterial, player.signalMaterial);
            Undo.RegisterCreatedObjectUndo(player.networkView.gameObject, "Rebuild network");
            EditorUtility.SetDirty(player);
            Debug.Log($"[Replay] Network baked: {net.Lanes.Count} lanes, {net.Junctions.Count} junctions, " +
                      $"{player.networkView.signalHeads.Length} signal heads (net_sha256 {net.NetSha256.Substring(0, 12)}…).");
            return true;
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
