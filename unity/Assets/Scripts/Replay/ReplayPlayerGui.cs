// Minimal IMGUI overlay for ReplayPlayer: demo picker, play/pause, speed, time slider,
// current signal phase and the most recent events. IMGUI needs no extra package and works
// with both input backends, which keeps the skeleton dependency-free.
using System.Collections.Generic;
using System.IO;
using UnityEngine;

namespace BlindingLights.Replay
{
    public partial class ReplayPlayer
    {
        [Header("UI")]
        public bool showGui = true;

        private static readonly float[] SpeedOptions = { 1f, 5f, 20f, 60f };
        private const int RecentEventCount = 6;

        private List<string> _demoFolders;
        private bool _showDemoList;
        private Vector2 _demoScroll;

        private void OnGUI()
        {
            if (!showGui || !Application.isPlaying) return;

            GUILayout.BeginArea(new Rect(10, 10, 430, Screen.height - 90), GUI.skin.box);
            DrawHeader();
            DrawDemoPicker();
            DrawStatus();
            DrawEvents();
            GUILayout.EndArea();

            DrawTimeBar();
        }

        private void DrawHeader()
        {
            if (Data == null)
            {
                GUILayout.Label("No replay loaded.");
                if (LastError != null) GUILayout.Label("Error: " + LastError);
                return;
            }
            GUILayout.Label($"<b>{Data.Scenario}</b>  |  {Data.ControllerName}", RichLabel);
            GUILayout.Label($"seed {Data.Seed}  |  density {Data.Density}  |  ambulance {(Data.AmbulanceEnabled ? "on" : "off")}  |  contract {Data.ContractVersion}");
            GUILayout.Label(Data.IntegrityOk
                ? "manifest sha256: OK"
                : "<color=red>manifest sha256: FAILED — " + string.Join("; ", Data.IntegrityProblems) + "</color>", RichLabel);
            GUILayout.Label("<i>One deterministic episode, not a statistical result (see rl/results/RESULTS.md).</i>", RichLabel);
        }

        private void DrawDemoPicker()
        {
            if (GUILayout.Button(_showDemoList ? "Hide demo list" : "Choose demo…"))
            {
                _showDemoList = !_showDemoList;
                if (_showDemoList) _demoFolders = ReplayLoader.FindReplayFolders(ResolvePath(demoRoot));
            }
            if (!_showDemoList || _demoFolders == null) return;

            if (_demoFolders.Count == 0) GUILayout.Label("No replay folders found under " + ResolvePath(demoRoot));
            _demoScroll = GUILayout.BeginScrollView(_demoScroll, GUILayout.Height(180));
            foreach (string folder in _demoFolders)
            {
                if (GUILayout.Button(Path.GetFileName(folder)))
                {
                    _showDemoList = false;
                    Load(folder);
                }
            }
            GUILayout.EndScrollView();
        }

        private void DrawStatus()
        {
            if (Data == null) return;
            int k = Mathf.Clamp(Mathf.FloorToInt(CurrentTime) - Data.T0, 0, Data.FrameCount - 1);
            var sig = Data.Signals[k];
            string phase = sig.Present ? sig.Phase : "n/a";
            if (sig.Present && Network.GreenPhaseNames.TryGetValue(sig.Phase, out string name)) phase += " (" + name + ")";

            int cars = 0, trams = 0, emergency = 0;
            foreach (var v in Data.Frames[k])
            {
                if (v.Kind == VehicleKind.Tram) trams++;
                else if (v.Kind == VehicleKind.Emergency) emergency++;
                else cars++;
            }

            GUILayout.Space(4);
            GUILayout.Label($"t = {CurrentTime:0.0} s   ({Data.T0}–{Data.T1})");
            GUILayout.Label($"phase: {phase}" + (sig.Present ? $"   for {sig.SecondsInState} s" : ""));
            GUILayout.Label($"vehicles: {cars} passenger, {trams} tram, {emergency} emergency");
            GUILayout.Label("<color=#3f8cf2>■</color> passenger  <color=#ff990d>■</color> tram  <color=#f21a1a>■</color> emergency", RichLabel);
        }

        private void DrawEvents()
        {
            if (Data == null || Data.Events.Count == 0) return;
            int last = LastEventIndexAtOrBefore(Mathf.FloorToInt(CurrentTime));
            GUILayout.Space(4);
            GUILayout.Label("Recent events:");
            for (int i = Mathf.Max(0, last - RecentEventCount + 1); i <= last; i++)
            {
                var e = Data.Events[i];
                GUILayout.Label($"  {e.T,5}  {e.Type}  {e.Ids}");
            }
        }

        private int LastEventIndexAtOrBefore(int t)
        {
            int lo = 0, hi = Data.Events.Count - 1, ans = -1;
            while (lo <= hi)
            {
                int mid = (lo + hi) / 2;
                if (Data.Events[mid].T <= t) { ans = mid; lo = mid + 1; } else hi = mid - 1;
            }
            return ans;
        }

        private void DrawTimeBar()
        {
            if (Data == null) return;
            GUILayout.BeginArea(new Rect(10, Screen.height - 70, Screen.width - 20, 60), GUI.skin.box);
            GUILayout.BeginHorizontal();
            if (GUILayout.Button(IsPlaying ? "Pause" : "Play", GUILayout.Width(70)))
            {
                if (!IsPlaying && CurrentTime >= Data.T1) SetTime(Data.T0);
                IsPlaying = !IsPlaying;
            }
            foreach (float s in SpeedOptions)
            {
                bool selected = Mathf.Approximately(playbackSpeed, s);
                if (GUILayout.Toggle(selected, $"{s:0}x", GUI.skin.button, GUILayout.Width(44)) && !selected) playbackSpeed = s;
            }
            GUILayout.Label($"{CurrentTime:0} s", GUILayout.Width(70));
            float t = GUILayout.HorizontalSlider(CurrentTime, Data.T0, Data.T1, GUILayout.ExpandWidth(true));
            if (!Mathf.Approximately(t, CurrentTime)) SetTime(t);
            GUILayout.EndHorizontal();
            GUILayout.EndArea();
        }

        private static GUIStyle _richLabel;
        private static GUIStyle RichLabel => _richLabel ??= new GUIStyle(GUI.skin.label) { richText = true, wordWrap = true };
    }
}
