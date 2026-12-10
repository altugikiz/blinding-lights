// Editor tools for the replay skeleton:
//  - Blinding Lights/Build Replay Scene      → (re)creates Assets/Scenes/ReplayScene.unity
//  - Blinding Lights/Render Preview Screenshot → loads the configured replay in edit mode, renders
//    the camera at a fixed time and writes Docs/screenshot.png (used in unity/README.md).
// Both are static so they also run headless:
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
        public const string ScreenshotPath = "Docs/screenshot.png"; // relative to the project folder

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

            var playerGo = new GameObject("ReplayPlayer");
            var player = playerGo.AddComponent<ReplayPlayer>();

            var camGo = new GameObject("Main Camera") { tag = "MainCamera" };
            var cam = camGo.AddComponent<Camera>();
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = new Color(0.12f, 0.13f, 0.15f);
            cam.nearClipPlane = 0.5f;
            cam.farClipPlane = 5000f;
            camGo.AddComponent<AudioListener>();
            var controller = camGo.AddComponent<ReplayCameraController>();
            controller.player = player;
            camGo.transform.SetPositionAndRotation(new Vector3(0f, 300f, 0f), Quaternion.Euler(60f, 0f, 0f));

            EditorSceneManager.SaveScene(scene, ScenePath);
            EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene(ScenePath, true) };
            Debug.Log("[Replay] Scene written to " + ScenePath);
        }

        [MenuItem("Blinding Lights/Render Preview Screenshot")]
        public static void RenderScreenshot()
        {
            RenderScreenshotAt(ScreenshotTime());
        }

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
            controller.Frame();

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

            // Leave the scene file untouched: remove what Load() generated and reopen without saving.
            player.ClearScene();
            EditorSceneManager.OpenScene(ScenePath, OpenSceneMode.Single);
            Debug.Log($"[Replay] Screenshot at t={time} s written to {ScreenshotPath}");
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
            if (GUILayout.Button("Browse replay folder…"))
            {
                string start = ReplayPlayer.ResolvePath(player.demoRoot);
                string picked = EditorUtility.OpenFolderPanel("Choose a replay folder (contains manifest.json)", start, "");
                if (!string.IsNullOrEmpty(picked))
                {
                    if (!File.Exists(Path.Combine(picked, "manifest.json")))
                        EditorUtility.DisplayDialog("Not a replay folder", "The folder has no manifest.json.", "OK");
                    else
                    {
                        Undo.RecordObject(player, "Set replay folder");
                        player.replayFolder = MakeProjectRelative(picked);
                        EditorUtility.SetDirty(player);
                    }
                }
            }

            if (Application.isPlaying && GUILayout.Button("Reload"))
                player.Load(player.replayFolder);
        }

        /// <summary>Stores paths relative to the project folder so the scene works on any clone.</summary>
        private static string MakeProjectRelative(string absolute)
        {
            string projectRoot = Path.GetFullPath(Path.Combine(Application.dataPath, ".."));
            string rel = Path.GetRelativePath(projectRoot, absolute);
            return rel.Replace('\\', '/');
        }
    }
}
