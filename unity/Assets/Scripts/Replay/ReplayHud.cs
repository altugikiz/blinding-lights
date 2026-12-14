// On-screen panel of the replay viewer (UI Toolkit): replay card, signal panel with legend, time line
// with events, demo list, help, and labels over the ambulance and the followed tram.
// Accessibility: every action has a key, text scales with the window and with the user's UI scale, and
// signal states and events are told by shape and text as well as colour. Colours and layout: ReplayHud.uss.
using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.UIElements;

namespace BlindingLights.Replay
{
    [RequireComponent(typeof(UIDocument))]
    public class ReplayHud : MonoBehaviour
    {
        public enum HudAction
        {
            PlayPause, StepBack, StepForward, JumpBack, JumpForward, Slower, Faster,
            PreviousEvent, NextEvent, SmallerUi, LargerUi, ToggleUi, Help, Demos,
        }

        /// <summary>One key per action. The camera keys (ReplayCameraController) are not reused.</summary>
        public static readonly IReadOnlyDictionary<KeyCode, HudAction> Keys = new Dictionary<KeyCode, HudAction>
        {
            { KeyCode.Space, HudAction.PlayPause },
            { KeyCode.Z, HudAction.StepBack }, { KeyCode.X, HudAction.StepForward },
            { KeyCode.C, HudAction.JumpBack }, { KeyCode.V, HudAction.JumpForward },
            { KeyCode.B, HudAction.Slower }, { KeyCode.N, HudAction.Faster },
            { KeyCode.J, HudAction.PreviousEvent }, { KeyCode.K, HudAction.NextEvent },
            { KeyCode.U, HudAction.SmallerUi }, { KeyCode.I, HudAction.LargerUi },
            { KeyCode.H, HudAction.ToggleUi }, { KeyCode.G, HudAction.Help }, { KeyCode.L, HudAction.Demos },
        };

        private const int JumpSeconds = 30;
        private const string EpisodeNote = "One deterministic episode, not a statistical result";
        private static readonly float[] UiScales = { 0.8f, 1f, 1.25f, 1.5f };
        private const string UiScalePref = "BlindingLights.UiScale";
        private static readonly Vector2 Reference = new Vector2(1920f, 1080f);

        public ReplayPlayer player;
        public ReplayCameraController cameraController;
        public StyleSheet styleSheet;

        private enum Drawer { None, Demos, Help }

        private PanelSettings _panelSettings;
        private VisualElement _root, _top, _bottom, _card, _signals, _table, _drawer, _world, _markers, _band, _track, _playhead;
        private Label _title, _subtitle, _integrity, _counts, _phase, _time, _event, _bannerError;
        private Button _play, _show, _demosButton, _helpButton, _scaleButton;
        private readonly List<Button> _speedButtons = new List<Button>();
        private readonly List<(JunctionApproach approach, string direction, SignalGlyph glyph, Label text)> _cells =
            new List<(JunctionApproach, string, SignalGlyph, Label)>();
        private readonly List<Label> _tags = new List<Label>();

        private Drawer _open = Drawer.None;
        private List<string> _demos = new List<string>();
        private int _selectedDemo;
        private ScrollView _demoScroll;
        private bool _uiHidden, _scrubbing;
        private int _scaleIndex = 1;
        private ReplayData _shownData;
        private NetworkData _shownNetwork;
        private string _shownError;
        private float _markerWidth = -1f;
        private Texture2D _bandTexture;

        /// <summary>True while the demo list uses the arrow keys; the camera then ignores its movement keys.</summary>
        public bool CapturesNavigationKeys => _open == Drawer.Demos;

        /// <summary>True when the pointer is over a panel, so the camera must not orbit or zoom.</summary>
        public bool PointerOverUi
        {
            get
            {
                if (_root?.panel == null) return false;
                Vector2 screen = Input.mousePosition;
                screen.y = Screen.height - screen.y;
                return _scrubbing || _root.panel.Pick(RuntimePanelUtils.ScreenToPanel(_root.panel, screen)) != null;
            }
        }

        // ------------------------------------------------------------------ lifecycle

        private void OnEnable()
        {
            var document = GetComponent<UIDocument>();
            // A copy, so that the UI scale never changes the asset.
            _panelSettings = Instantiate(document.panelSettings);
            document.panelSettings = _panelSettings;
            float saved = PlayerPrefs.GetFloat(UiScalePref, 1f);
            for (int i = 0; i < UiScales.Length; i++)
                if (Mathf.Approximately(UiScales[i], saved)) _scaleIndex = i;

            Build(document.rootVisualElement);
            ApplyUiScale();
        }

        private void OnDisable()
        {
            if (_panelSettings != null) Destroy(_panelSettings);
            if (_bandTexture != null) Destroy(_bandTexture);
        }

        private void Update()
        {
            foreach (var kv in Keys)
                if (Input.GetKeyDown(kv.Key)) Do(kv.Value);
            if (_open == Drawer.Demos)
            {
                if (Input.GetKeyDown(KeyCode.DownArrow)) SelectDemo(_selectedDemo + 1);
                if (Input.GetKeyDown(KeyCode.UpArrow)) SelectDemo(_selectedDemo - 1);
                if (Input.GetKeyDown(KeyCode.Return) || Input.GetKeyDown(KeyCode.KeypadEnter)) LoadDemo(_selectedDemo);
            }
            if (_open != Drawer.None && Input.GetKeyDown(KeyCode.Escape)) Open(Drawer.None);
        }

        private void LateUpdate() => Refresh();

        /// <summary>Runs one action; the buttons and the keys both come here.</summary>
        public void Do(HudAction action)
        {
            switch (action)
            {
                case HudAction.PlayPause: player.TogglePlay(); break;
                case HudAction.StepBack: player.StepBy(-1); break;
                case HudAction.StepForward: player.StepBy(1); break;
                case HudAction.JumpBack: player.StepBy(-JumpSeconds); break;
                case HudAction.JumpForward: player.StepBy(JumpSeconds); break;
                case HudAction.Slower: player.ChangeSpeed(-1); break;
                case HudAction.Faster: player.ChangeSpeed(1); break;
                case HudAction.PreviousEvent: player.JumpToEvent(-1); break;
                case HudAction.NextEvent: player.JumpToEvent(1); break;
                case HudAction.SmallerUi: SetUiScale(_scaleIndex - 1); break;
                case HudAction.LargerUi: SetUiScale(_scaleIndex + 1); break;
                case HudAction.ToggleUi: _uiHidden = !_uiHidden; if (_uiHidden) Open(Drawer.None); break;
                case HudAction.Help: OpenOrClose(Drawer.Help); break;
                case HudAction.Demos: OpenOrClose(Drawer.Demos); break;
            }
        }

        private void SetUiScale(int index)
        {
            _scaleIndex = Mathf.Clamp(index, 0, UiScales.Length - 1);
            PlayerPrefs.SetFloat(UiScalePref, UiScales[_scaleIndex]);
            ApplyUiScale();
        }

        private void ApplyUiScale()
        {
            // Smaller reference = larger interface. Expand keeps the whole reference area visible in any window shape.
            Vector2 r = Reference / UiScales[_scaleIndex];
            _panelSettings.scaleMode = PanelScaleMode.ScaleWithScreenSize;
            _panelSettings.screenMatchMode = PanelScreenMatchMode.Expand;
            _panelSettings.referenceResolution = new Vector2Int(Mathf.RoundToInt(r.x), Mathf.RoundToInt(r.y));
            _scaleButton.text = $"{UiScales[_scaleIndex] * 100f:0}%";
        }

        // ------------------------------------------------------------------ building

        private void Build(VisualElement documentRoot)
        {
            documentRoot.Clear();
            documentRoot.pickingMode = PickingMode.Ignore;
            if (styleSheet != null) documentRoot.styleSheets.Add(styleSheet);

            _world = Add(documentRoot, "world", pick: false);
            _root = Add(documentRoot, "hud", pick: false);
            _top = Add(_root, "top", pick: false);
            BuildLeft(_top);
            BuildBanner(_top);
            BuildSignals(_top);
            BuildBottom(_root);
            _show = MakeButton(documentRoot, "Show UI (H)", () => Do(HudAction.ToggleUi));
            _show.AddToClassList("show");
        }

        private void BuildLeft(VisualElement parent)
        {
            var left = Add(parent, "left", pick: false);
            _card = Add(left, "panel");
            _title = AddLabel(_card, "", "title");
            _subtitle = AddLabel(_card, "", "muted");
            _counts = AddLabel(_card, "");
            _integrity = AddLabel(_card, "", "muted");
            var row = Add(_card, "row");
            row.style.marginTop = 8;
            _demosButton = MakeButton(row, "Demos (L)", () => Do(HudAction.Demos));
            _helpButton = MakeButton(row, "Help (G)", () => Do(HudAction.Help));
            MakeButton(row, "Hide (H)", () => Do(HudAction.ToggleUi));

            _drawer = Add(left, "panel");
            _drawer.AddToClassList("drawer");
        }

        private void BuildBanner(VisualElement parent)
        {
            var banner = Add(parent, "panel", pick: false);
            banner.AddToClassList("banner");
            AddLabel(banner, EpisodeNote, "muted");
            _bannerError = AddLabel(banner, "", "bad");
        }

        private void BuildSignals(VisualElement parent)
        {
            _signals = Add(parent, "panel");
            _signals.AddToClassList("signals");
            _phase = AddLabel(_signals, "", "title");
            _table = Add(_signals, "table");

            var legend = Add(_signals, "legend");
            AddLegend(legend, 'G', "Go (protected)");
            AddLegend(legend, 'g', "Go, but yield");
            AddLegend(legend, 'y', "Yellow");
            AddLegend(legend, 'r', "Stop");
            AddLabel(_signals, "Road marks past the stop lines use these shapes.", "muted");
        }

        private static void AddLegend(VisualElement parent, char state, string text)
        {
            var item = Add(parent, "legend-item");
            item.Add(new SignalGlyph(state));
            AddLabel(item, text);
        }

        private void BuildBottom(VisualElement parent)
        {
            _bottom = Add(parent, "panel");
            _bottom.AddToClassList("bottom");
            _markers = Add(_bottom, "markers");

            _track = Add(_bottom, "track");
            _band = Add(_track, "band", pick: false);
            _playhead = Add(_track, "playhead", pick: false);
            _track.RegisterCallback<PointerDownEvent>(e =>
            {
                _track.CapturePointer(e.pointerId);
                _scrubbing = true;
                Scrub(e.localPosition.x);
            });
            _track.RegisterCallback<PointerMoveEvent>(e => { if (_scrubbing) Scrub(e.localPosition.x); });
            _track.RegisterCallback<PointerUpEvent>(e => { _track.ReleasePointer(e.pointerId); _scrubbing = false; });
            _track.RegisterCallback<PointerCaptureOutEvent>(_ => _scrubbing = false);

            var row = Add(_bottom, "controls");
            // Groups wrap as a whole when the text is large.
            var transport = Add(row, "group");
            _play = MakeButton(transport, "Play", () => Do(HudAction.PlayPause));
            _play.AddToClassList("play");
            MakeButton(transport, $"-{JumpSeconds} s", () => Do(HudAction.JumpBack));
            MakeButton(transport, "-1 s", () => Do(HudAction.StepBack));
            MakeButton(transport, "+1 s", () => Do(HudAction.StepForward));
            MakeButton(transport, $"+{JumpSeconds} s", () => Do(HudAction.JumpForward));
            _time = AddLabel(transport, "", "time");

            var speedGroup = Add(row, "group");
            AddLabel(speedGroup, "Speed", "key");
            foreach (float s in ReplayPlayer.SpeedOptions)
            {
                float speed = s;
                _speedButtons.Add(MakeButton(speedGroup, $"{s:0}x", () => player.playbackSpeed = speed));
            }

            var events = Add(row, "group");
            MakeButton(events, "Prev event", () => Do(HudAction.PreviousEvent));
            MakeButton(events, "Next event", () => Do(HudAction.NextEvent));
            _event = AddLabel(row, "", "event");

            var size = Add(row, "group");
            size.AddToClassList("last");
            AddLabel(size, "Text size", "key");
            MakeButton(size, "A-", () => Do(HudAction.SmallerUi));
            _scaleButton = MakeButton(size, "100%", () => SetUiScale(1));
            MakeButton(size, "A+", () => Do(HudAction.LargerUi));
        }

        private void BuildTable()
        {
            _table.Clear();
            _cells.Clear();
            var head = Add(_table, "table-row");
            AddLabel(head, "Approach", "cell-name").AddToClassList("muted");
            foreach (string h in new[] { "Ahead", "Left", "Right", "U-turn" }) AddLabel(head, h, "head");

            foreach (var approach in JunctionApproach.FromNetwork(player.Network))
            {
                var row = Add(_table, "table-row");
                AddLabel(row, approach.Name, "cell-name");
                foreach (string direction in approach.IsTram ? new[] { "s" } : new[] { "s", "l", "r", "t" })
                {
                    var cell = Add(row, "cell");
                    var glyph = new SignalGlyph();
                    cell.Add(glyph);
                    _cells.Add((approach, direction, glyph, AddLabel(cell, "", "cell-text")));
                }
            }
        }

        // ------------------------------------------------------------------ drawer: demo list and help

        private void OpenOrClose(Drawer drawer)
        {
            _uiHidden = false;
            Open(_open == drawer ? Drawer.None : drawer);
        }

        private void Open(Drawer drawer)
        {
            _open = drawer;
            _drawer.Clear();
            _demoScroll = null;
            if (drawer == Drawer.Demos) BuildDemoList();
            else if (drawer == Drawer.Help) BuildHelp();
        }

        private void BuildDemoList()
        {
            _demos = player.FindDemos();
            AddLabel(_drawer, $"Demos ({_demos.Count})", "title");
            AddLabel(_drawer, "Up / Down: choose · Enter: load · Esc: close", "muted");
            if (_demos.Count == 0)
            {
                AddLabel(_drawer, "No replay folders found under " + ReplayPlayer.ResolvePath(player.demoRoot), "bad");
                return;
            }
            _demoScroll = new ScrollView(ScrollViewMode.Vertical);
            _demoScroll.AddToClassList("scroll");
            _drawer.Add(_demoScroll);
            for (int i = 0; i < _demos.Count; i++)
            {
                int index = i;
                MakeButton(_demoScroll, Path.GetFileName(_demos[i]), () => LoadDemo(index)).AddToClassList("demo");
            }
            string loaded = player.Data != null ? Path.GetFileName(player.Data.FolderPath.TrimEnd('/', '\\')) : null;
            SelectDemo(Mathf.Max(0, _demos.FindIndex(d => Path.GetFileName(d) == loaded)));
        }

        private void SelectDemo(int index)
        {
            if (_demos.Count == 0 || _demoScroll == null) return;
            _selectedDemo = (index + _demos.Count) % _demos.Count;
            var scroll = _demoScroll;
            for (int i = 0; i < scroll.contentContainer.childCount; i++)
                scroll.contentContainer[i].EnableInClassList("selected", i == _selectedDemo);
            var selected = scroll.contentContainer[_selectedDemo];
            scroll.schedule.Execute(() => { if (selected.panel != null) scroll.ScrollTo(selected); });
        }

        private void LoadDemo(int index)
        {
            if (index < 0 || index >= _demos.Count) return;
            string folder = _demos[index];
            Open(Drawer.None);
            player.Load(folder);
        }

        private void BuildHelp()
        {
            AddLabel(_drawer, "Keys and signs", "title");
            var scroll = new ScrollView(ScrollViewMode.Vertical);
            scroll.AddToClassList("scroll");
            _drawer.Add(scroll);
            AddLabel(scroll, "Playback", "section");
            AddHelp(scroll, "Space", "Play or pause");
            AddHelp(scroll, "Z / X", "Back / forward 1 second");
            AddHelp(scroll, "C / V", $"Back / forward {JumpSeconds} seconds");
            AddHelp(scroll, "B / N", "Slower / faster");
            AddHelp(scroll, "J / K", "Previous / next event");
            AddLabel(scroll, "Interface", "section");
            AddHelp(scroll, "L", "Demo list");
            AddHelp(scroll, "U / I", "Smaller / larger text");
            AddHelp(scroll, "H", "Hide or show the interface");
            AddHelp(scroll, "G", "This help");
            AddLabel(scroll, "Camera: watch mode", "section");
            AddHelp(scroll, "Drag / wheel", "Orbit / zoom");
            AddHelp(scroll, "WASD, arrows", "Move");
            AddHelp(scroll, "1 / 2 / 3", "Top, oblique, street view");
            AddHelp(scroll, "F / R", "Frame the junction / slow orbit");
            AddHelp(scroll, "T", "Follow the next tram (Esc: stop)");
            AddLabel(scroll, "Camera: free flight", "section");
            AddHelp(scroll, "Tab", "Switch mode");
            AddHelp(scroll, "WASD, E / Q", "Fly, up / down (Shift: fast)");
            AddHelp(scroll, "Esc", "Release the mouse");
            AddLabel(scroll, "Time line", "section");
            AddHelp(scroll, "!", "Warning: collision or conflict");
            AddHelp(scroll, "A", "Ambulance requests or has green");
            AddHelp(scroll, "T", "Tram at the stop line or served");
            AddLabel(scroll, "A number after the letter: that many events at this place. The band shows the recorded phases: " +
                             "blue = Meltem, orange = tram, violet = Baha Sürelsan, pale yellow = yellow, dark = all red. " +
                             "Real-plan replays: light blue = P1 (west), dark blue = P2 (east), light violet = P3 (south), " +
                             "dark violet = P4 (north), orange = PT.", "muted");
        }

        private static void AddHelp(VisualElement parent, string key, string text)
        {
            var row = Add(parent, "help-row");
            AddLabel(row, key, "help-key");
            AddLabel(row, text, "help-text");
        }

        // ------------------------------------------------------------------ refresh

        private void Refresh()
        {
            if (_root == null || player == null) return;
            var data = player.Data;
            if (data != _shownData || player.LastError != _shownError || _title.text.Length == 0)
            {
                _shownData = data;
                _shownError = player.LastError;
                ShowReplayInfo(data);
            }
            if (data != null && player.Network != _shownNetwork)
            {
                _shownNetwork = player.Network;
                BuildTable();
            }

            Show(_card.parent, !_uiHidden);
            Show(_drawer, _open != Drawer.None);
            Show(_signals, !_uiHidden && data != null);
            Show(_bottom, !_uiHidden && data != null);
            Show(_show, _uiHidden);
            Show(_bannerError, _bannerError.text.Length > 0); // stays visible when the interface is hidden
            _top.style.justifyContent = _uiHidden ? Justify.Center : Justify.SpaceBetween;
            _demosButton.EnableInClassList("on", _open == Drawer.Demos);
            _helpButton.EnableInClassList("on", _open == Drawer.Help);

            UpdateTags();
            if (data == null) return;

            int k = Mathf.Clamp(Mathf.FloorToInt(player.CurrentTime) - data.T0, 0, data.FrameCount - 1);
            ShowCounts(data.Frames[k]);
            ShowSignals(data.Signals[k]);
            ShowTimeline(data);
        }

        private void ShowReplayInfo(ReplayData data)
        {
            _markerWidth = -1f;
            if (data == null)
            {
                _title.text = "No replay loaded";
                _subtitle.text = "Choose a demo to begin (L).";
                _counts.text = _integrity.text = "";
                _bannerError.text = _shownError != null ? "Could not load this replay: " + _shownError : "";
                return;
            }
            _title.text = data.Scenario;
            _subtitle.text = $"Controller: {data.ControllerName}\nSeed {data.Seed} · demand {data.Density} · ambulance {(data.AmbulanceEnabled ? "on" : "off")}";
            _integrity.text = data.IntegrityOk ? "Data check (sha256): OK" : "Data check (sha256): FAILED\n" + string.Join("\n", data.IntegrityProblems);
            _integrity.EnableInClassList("bad", !data.IntegrityOk);
            _integrity.EnableInClassList("muted", data.IntegrityOk);
            _bannerError.text = data.IntegrityOk ? "" : "Integrity FAILED: this replay is not valid";
            if (_shownError != null) _bannerError.text = "Could not load the other replay: " + _shownError;
            BuildBand(data);
        }

        private void ShowCounts(VehicleSample[] frame)
        {
            int cars = 0, trams = 0, ambulances = 0;
            foreach (var v in frame)
            {
                if (v.Kind == VehicleKind.Tram) trams++;
                else if (v.Kind == VehicleKind.Emergency) ambulances++;
                else cars++;
            }
            _counts.text = $"Now: {cars} car{Plural(cars)} · {trams} tram{Plural(trams)} · {ambulances} ambulance{Plural(ambulances)}";
        }

        private static string Plural(int n) => n == 1 ? "" : "s";

        private void ShowSignals(SignalSample s)
        {
            _phase.text = s.Present ? $"{PhaseName(s.Phase)} · {s.SecondsInState} s" : "Signal data unavailable";
            foreach (var (approach, direction, glyph, text) in _cells)
            {
                char c = approach.StateOf(direction, s.Present ? s.State : null);
                glyph.State = c;
                text.text = CellText(c);
            }
        }

        private string PhaseName(string phase) => PhaseLabel(phase, player.Network.GreenPhaseNames);

        /// <summary>
        /// Green phases of the municipal real-plan replays (manifest "phase_labels"; rl/real_plan_study/rp_config.py
        /// PHASES and rp_detectors.py PHASE_APPROACH). replay/network/phases.json names only the 0/1/2 plan.
        /// </summary>
        public static readonly IReadOnlyDictionary<string, string> RealPlanPhaseNames = new Dictionary<string, string>
        {
            { "P1", "P1 · Meltem west approach" },
            { "P2", "P2 · Meltem east approach" },
            { "P3", "P3 · Baha Sürelsan south approach" },
            { "P4", "P4 · Baha Sürelsan north approach" },
            { "PT", "PT · Tram" },
        };

        /// <summary>Signal-panel text for a recorded phase value ("Phase x" only for an unknown green phase).</summary>
        public static string PhaseLabel(string phase, IReadOnlyDictionary<string, string> greenPhaseNames)
        {
            if (phase == "yellow") return "Yellow";
            if (phase == "allred") return "All red";
            if (RealPlanPhaseNames.TryGetValue(phase, out string real)) return real;
            return greenPhaseNames != null && greenPhaseNames.TryGetValue(phase, out string n) ? n : "Phase " + phase;
        }

        private static string CellText(char c)
        {
            switch (c)
            {
                case 'G': return "Go";
                case 'g': return "Yield";
                case 'y': case 'Y': return "Yellow";
                case 'r': case 'R': return "Stop";
                case '*': return "Mixed";
                case '-': return "–";
                default: return "?";
            }
        }

        // ------------------------------------------------------------------ time line

        private void ShowTimeline(ReplayData data)
        {
            float range = Mathf.Max(1f, data.T1 - data.T0);
            _playhead.style.left = Length.Percent((player.CurrentTime - data.T0) / range * 100f);
            _time.text = $"{Clock(player.CurrentTime)} / {Clock(data.T1)}";
            _play.text = player.IsPlaying ? "Pause" : player.AtEnd ? "Replay" : "Play";
            for (int i = 0; i < _speedButtons.Count; i++)
                _speedButtons[i].EnableInClassList("on", Mathf.Approximately(player.playbackSpeed, ReplayPlayer.SpeedOptions[i]));

            int e = player.CurrentEventIndex();
            if (data.Events.Count == 0) _event.text = "No events in this replay";
            else if (e < 0) _event.text = "No event yet";
            else _event.text = $"{Clock(data.Events[e].T)}  {EventName(data.Events[e].Type)}";

            float width = _markers.resolvedStyle.width;
            if (!float.IsNaN(width) && width > 1f && Mathf.Abs(width - _markerWidth) > 1f)
            {
                _markerWidth = width;
                BuildMarkers(data, width);
            }
        }

        /// <summary>One marker per 56 px slot; the most important event kind gives the look, a number tells how many.</summary>
        private void BuildMarkers(ReplayData data, float width)
        {
            const float slotWidth = 56f;
            _markers.Clear();
            int slots = Mathf.Max(1, Mathf.FloorToInt(width / slotWidth));
            float range = Mathf.Max(1f, data.T1 - data.T0);
            var bySlot = new SortedDictionary<int, List<ReplayEvent>>();
            foreach (var e in data.Events)
            {
                if (MarkerKind(e.Type) == 0) continue;
                int slot = Mathf.Clamp(Mathf.FloorToInt((e.T - data.T0) / range * slots), 0, slots - 1);
                if (!bySlot.TryGetValue(slot, out var list)) bySlot[slot] = list = new List<ReplayEvent>();
                list.Add(e);
            }
            foreach (var kv in bySlot)
            {
                var main = kv.Value[0];
                foreach (var e in kv.Value)
                    if (MarkerKind(e.Type) > MarkerKind(main.Type)) main = e;
                int kind = MarkerKind(main.Type);
                float at = main.T;
                var b = new Button(() => { player.IsPlaying = false; player.SetTime(at); }) { focusable = false };
                b.text = (kind == 3 ? "!" : kind == 2 ? "A" : "T") + (kv.Value.Count > 1 ? " " + kv.Value.Count : "");
                b.AddToClassList("marker");
                b.AddToClassList(kind == 3 ? "warning" : kind == 2 ? "ambulance" : "tram");
                // Centre of the slot, so neighbours never overlap; the click goes to the exact second.
                b.style.left = Length.Percent((kv.Key + 0.5f) / slots * 100f);
                _markers.Add(b);
            }
        }

        /// <summary>3 = warning, 2 = ambulance, 1 = tram, 0 = no marker (still reached with J / K).</summary>
        private static int MarkerKind(string type)
        {
            switch (type)
            {
                case "collision_warning": case "junction_conflict_warning": return 3;
                case "ambulance_request": case "ambulance_served": return 2;
                case "tram_stopline": case "tram_served": return 1;
                default: return 0;
            }
        }

        private static string EventName(string type)
        {
            switch (type)
            {
                case "ambulance_insert": return "Ambulance enters the network";
                case "ambulance_request": return "Ambulance requests green";
                case "ambulance_served": return "Ambulance has green";
                case "ambulance_exit": return "Ambulance has cleared the junction";
                case "tram_detected": return "Tram detected";
                case "tram_stopline": return "Tram at the stop line";
                case "tram_served": return "Tram served";
                case "tram_force": return "Tram phase served, tram at stop line";
                case "collision_warning": return "Warning: collision";
                case "junction_conflict_warning": return "Warning: conflict in the junction";
                default: return type;
            }
        }

        /// <summary>One pixel per second, coloured by the recorded phase.</summary>
        private void BuildBand(ReplayData data)
        {
            if (_bandTexture != null) Destroy(_bandTexture);
            _bandTexture = new Texture2D(data.FrameCount, 1, TextureFormat.RGBA32, false)
            {
                filterMode = FilterMode.Point, wrapMode = TextureWrapMode.Clamp,
            };
            var pixels = new Color32[data.FrameCount];
            for (int i = 0; i < pixels.Length; i++) pixels[i] = PhaseColor(data.Signals[i].Present ? data.Signals[i].Phase : null);
            _bandTexture.SetPixels32(pixels);
            _bandTexture.Apply();
            _band.style.backgroundImage = Background.FromTexture2D(_bandTexture);
        }

        /// <summary>Grey: no signal data or an unknown phase.</summary>
        public static readonly Color32 NoPhaseColor = new Color32(0x80, 0x80, 0x80, 0xFF);

        /// <summary>
        /// Time-line band colour of a recorded phase. Meltem = blue, tram = orange, Baha Sürelsan = violet; in the
        /// real plan the first approach of each street (P1 west, P3 south) is light and the second (P2 east, P4 north) dark.
        /// </summary>
        public static Color32 PhaseColor(string phase)
        {
            switch (phase)
            {
                case "0": case "P1": return new Color32(0x6F, 0xB1, 0xF2, 0xFF);
                case "P2": return new Color32(0x2F, 0x6F, 0xB8, 0xFF);
                case "1": case "PT": return new Color32(0xFF, 0x9F, 0x45, 0xFF);
                case "2": case "P3": return new Color32(0x8B, 0x6F, 0xD6, 0xFF);
                case "P4": return new Color32(0x5A, 0x3F, 0xA6, 0xFF);
                case "yellow": return new Color32(0xFF, 0xE0, 0x8A, 0xFF);
                case "allred": return new Color32(0x3A, 0x42, 0x55, 0xFF);
                default: return NoPhaseColor;
            }
        }

        private void Scrub(float x)
        {
            if (player.Data == null) return;
            float width = Mathf.Max(1f, _track.contentRect.width);
            player.SetTime(Mathf.Lerp(player.Data.T0, player.Data.T1, Mathf.Clamp01(x / width)));
        }

        private static string Clock(float seconds)
        {
            int s = Mathf.FloorToInt(seconds);
            return $"{s / 3600}:{s / 60 % 60:00}:{s % 60:00}";
        }

        // ------------------------------------------------------------------ labels over vehicles

        private void UpdateTags()
        {
            int used = 0;
            if (!_uiHidden && player.Data != null && Camera.main != null)
            {
                foreach (string id in player.ActiveVehicleIds(VehicleKind.Emergency)) PlaceTag(used++, id, "Ambulance", "ambulance", 3.4f);
                string followed = cameraController != null ? cameraController.FollowedVehicleId : null;
                if (followed != null) PlaceTag(used++, followed, "Tram (followed)", "tram", 4.2f);
            }
            for (int i = used; i < _tags.Count; i++) Show(_tags[i], false);
        }

        private void PlaceTag(int index, string vehicleId, string text, string cssClass, float height)
        {
            while (_tags.Count <= index) _tags.Add(AddLabel(_world, "", "tag"));
            Label tag = _tags[index];
            Transform t = player.VehicleTransform(vehicleId);
            if (t == null) { Show(tag, false); return; }
            Vector3 point = t.position + Vector3.up * height;
            Vector3 v = Camera.main.WorldToViewportPoint(point);
            bool visible = v.z > 0f && v.x > 0f && v.x < 1f && v.y > 0f && v.y < 1f;
            Show(tag, visible);
            if (!visible) return;
            tag.text = text;
            tag.EnableInClassList("ambulance", cssClass == "ambulance");
            tag.EnableInClassList("tram", cssClass == "tram");
            Vector2 p = RuntimePanelUtils.CameraTransformWorldToPanel(_world.panel, point, Camera.main);
            tag.style.left = p.x;
            tag.style.top = p.y;
        }

        // ------------------------------------------------------------------ element helpers

        private static void Show(VisualElement e, bool visible) => e.style.display = visible ? DisplayStyle.Flex : DisplayStyle.None;

        private static VisualElement Add(VisualElement parent, string cssClass, bool pick = true)
        {
            var e = new VisualElement { pickingMode = pick ? PickingMode.Position : PickingMode.Ignore };
            e.AddToClassList(cssClass);
            parent.Add(e);
            return e;
        }

        private static Label AddLabel(VisualElement parent, string text, string cssClass = null)
        {
            var l = new Label(text) { pickingMode = PickingMode.Ignore };
            if (cssClass != null) l.AddToClassList(cssClass);
            parent.Add(l);
            return l;
        }

        /// <summary>Buttons do not take the keyboard focus: Space always means play / pause.</summary>
        private static Button MakeButton(VisualElement parent, string text, Action onClick)
        {
            var b = new Button(onClick) { text = text, focusable = false };
            b.AddToClassList("btn");
            parent.Add(b);
            return b;
        }
    }
}
