// Two camera modes (Tab switches between them). Legacy Input Manager.
//
// Watch (default, cursor free so the time bar and panel stay usable):
//   left mouse drag  orbit            mouse wheel  zoom            W A S D  move the target on the ground
//   1 / 2 / 3        preset views (top-down / oblique / street level)
//   F                frame the junction    R  slow auto-orbit on/off
//   T                follow the next tram (press again for the next one)    Esc  stop following
//
// Free fly (cursor locked, no mouse button needed):
//   mouse            look              W A S D  fly              E / Q  up / down
//   Shift            4× faster         Esc      release the cursor (click the Game view to lock it again)
using System.Collections.Generic;
using UnityEngine;

namespace BlindingLights.Replay
{
    [RequireComponent(typeof(Camera))]
    public class ReplayCameraController : MonoBehaviour
    {
        public enum Mode { Watch, FreeFly }

        public ReplayPlayer player;
        public Mode mode = Mode.Watch;
        public KeyCode toggleModeKey = KeyCode.Tab;
        public bool showHelp = true;

        [Header("Watch")]
        public float orbitSpeed = 4f;          // degrees per mouse unit
        public float zoomStep = 0.15f;         // fraction of the distance per wheel notch
        public float panSpeed = 0.8f;          // distances per second
        public float minDistance = 8f;
        public float maxDistance = 1500f;
        public float smoothTime = 0.25f;
        public float autoOrbitDegreesPerSecond = 6f;

        [Header("Free fly")]
        public float lookSensitivity = 2.5f;
        public float flySpeed = 25f;           // m/s, Shift multiplies by 4

        [Header("Start view")]
        public float startDistance = 120f;
        public float startPitch = 48f;
        public float startYaw = 0f;

        // Watch state: target values and smoothed values.
        private Vector3 _pivot, _pivotTarget, _pivotVelocity;
        private float _distance, _distanceTarget, _distanceVelocity;
        private float _yaw, _yawTarget, _pitch, _pitchTarget;
        private bool _autoOrbit;
        private string _followId;
        private int _followIndex = -1;

        // Free-fly state.
        private float _flyYaw, _flyPitch;

        private bool _framed;
        private Mode _lastMode;

        private void OnEnable()
        {
            _lastMode = mode;
            Frame(true);
        }

        private void OnDisable() => ReleaseCursor();

        private void LateUpdate()
        {
            if (!_framed && player != null && player.Data != null) Frame(true);

            if (Input.GetKeyDown(toggleModeKey)) SetMode(mode == Mode.Watch ? Mode.FreeFly : Mode.Watch);
            if (mode != _lastMode) SetMode(mode); // changed in the Inspector

            if (mode == Mode.FreeFly) UpdateFreeFly();
            else UpdateWatch();
        }

        public void SetMode(Mode newMode)
        {
            if (newMode == Mode.FreeFly)
            {
                // Continue from the current view.
                Vector3 e = transform.rotation.eulerAngles;
                _flyYaw = e.y;
                _flyPitch = e.x > 180f ? e.x - 360f : e.x;
                LockCursor();
            }
            else
            {
                // Orbit around the ground point the camera looks at.
                ReleaseCursor();
                Vector3 fwd = transform.forward;
                float t = fwd.y < -0.05f ? -transform.position.y / fwd.y : _distance;
                _pivot = _pivotTarget = transform.position + fwd * Mathf.Clamp(t, minDistance, maxDistance);
                _distance = _distanceTarget = Vector3.Distance(transform.position, _pivot);
                Vector3 e = Quaternion.LookRotation(fwd).eulerAngles;
                _yaw = _yawTarget = e.y;
                _pitch = _pitchTarget = Mathf.Clamp(e.x > 180f ? e.x - 360f : e.x, 5f, 89f);
            }
            mode = _lastMode = newMode;
        }

        // ------------------------------------------------------------------ watch

        private void UpdateWatch()
        {
            float dt = Time.unscaledDeltaTime;
            bool overGui = GUIUtility.hotControl != 0;

            if (Input.GetKeyDown(KeyCode.F)) { StopFollowing(); Frame(false); }
            if (Input.GetKeyDown(KeyCode.Alpha1)) Preset(90f, 1.4f);
            if (Input.GetKeyDown(KeyCode.Alpha2)) Preset(55f, 1.0f);
            if (Input.GetKeyDown(KeyCode.Alpha3)) Preset(12f, 0.35f);
            if (Input.GetKeyDown(KeyCode.R)) _autoOrbit = !_autoOrbit;
            if (Input.GetKeyDown(KeyCode.T)) FollowNextTram();
            if (Input.GetKeyDown(KeyCode.Escape)) StopFollowing();

            if (Input.GetMouseButton(0) && !overGui)
            {
                _yawTarget += Input.GetAxis("Mouse X") * orbitSpeed;
                _pitchTarget = Mathf.Clamp(_pitchTarget - Input.GetAxis("Mouse Y") * orbitSpeed, 5f, 89f);
            }
            if (_autoOrbit) _yawTarget += autoOrbitDegreesPerSecond * dt;

            float wheel = Input.GetAxis("Mouse ScrollWheel");
            if (Mathf.Abs(wheel) > 1e-4f)
                _distanceTarget = Mathf.Clamp(_distanceTarget * (1f - Mathf.Sign(wheel) * zoomStep * Mathf.Min(Mathf.Abs(wheel) * 10f, 3f)),
                                              minDistance, maxDistance);

            Vector3 move = new Vector3(Input.GetAxis("Horizontal"), 0f, Input.GetAxis("Vertical"));
            if (move.sqrMagnitude > 1e-4f)
            {
                StopFollowing();
                _pivotTarget += Quaternion.Euler(0f, _yaw, 0f) * move * (_distance * panSpeed * dt);
            }

            Transform followed = player != null ? player.VehicleTransform(_followId) : null;
            if (_followId != null && followed == null) StopFollowing(); // vehicle left the network
            if (followed != null) _pivotTarget = new Vector3(followed.position.x, 0f, followed.position.z);

            _pivot = Vector3.SmoothDamp(_pivot, _pivotTarget, ref _pivotVelocity, followed != null ? 0.1f : smoothTime, Mathf.Infinity, dt);
            _distance = Mathf.SmoothDamp(_distance, _distanceTarget, ref _distanceVelocity, smoothTime, Mathf.Infinity, dt);
            _yaw = Mathf.LerpAngle(_yaw, _yawTarget, 1f - Mathf.Exp(-dt / Mathf.Max(smoothTime * 0.5f, 1e-3f)));
            _pitch = Mathf.Lerp(_pitch, _pitchTarget, 1f - Mathf.Exp(-dt / Mathf.Max(smoothTime * 0.5f, 1e-3f)));
            ApplyOrbit();
        }

        private void Preset(float pitch, float distanceFactor)
        {
            _pitchTarget = pitch;
            _distanceTarget = Mathf.Clamp(startDistance * distanceFactor, minDistance, maxDistance);
        }

        private void FollowNextTram()
        {
            if (player == null) return;
            List<string> trams = player.ActiveVehicleIds(VehicleKind.Tram);
            if (trams.Count == 0) { StopFollowing(); return; }
            _followIndex = (_followIndex + 1) % trams.Count;
            _followId = trams[_followIndex];
        }

        private void StopFollowing()
        {
            _followId = null;
            _followIndex = -1;
        }

        private void ApplyOrbit()
        {
            var rot = Quaternion.Euler(_pitch, _yaw, 0f);
            transform.SetPositionAndRotation(_pivot - rot * Vector3.forward * _distance, rot);
        }

        /// <summary>Points the camera at the controlled junction (immediately when <paramref name="snap"/>).</summary>
        public void Frame(bool snap)
        {
            _pivotTarget = player != null ? player.ControlledJunctionCenter() : Vector3.zero;
            _distanceTarget = startDistance;
            _pitchTarget = startPitch;
            _yawTarget = startYaw;
            if (snap)
            {
                _pivot = _pivotTarget;
                _distance = _distanceTarget;
                _pitch = _pitchTarget;
                _yaw = _yawTarget;
                _pivotVelocity = Vector3.zero;
                _distanceVelocity = 0f;
                if (mode == Mode.Watch) ApplyOrbit();
            }
            _framed = player != null && player.Data != null;
        }

        // ------------------------------------------------------------------ free fly

        private void UpdateFreeFly()
        {
            float dt = Time.unscaledDeltaTime;
            if (Input.GetKeyDown(KeyCode.Escape)) ReleaseCursor();
            else if (Input.GetMouseButtonDown(0) && Cursor.lockState != CursorLockMode.Locked) LockCursor();

            if (Cursor.lockState == CursorLockMode.Locked)
            {
                _flyYaw += Input.GetAxis("Mouse X") * lookSensitivity;
                _flyPitch = Mathf.Clamp(_flyPitch - Input.GetAxis("Mouse Y") * lookSensitivity, -89f, 89f);
            }
            transform.rotation = Quaternion.Euler(_flyPitch, _flyYaw, 0f);

            float up = (Input.GetKey(KeyCode.E) ? 1f : 0f) - (Input.GetKey(KeyCode.Q) ? 1f : 0f);
            Vector3 move = transform.right * Input.GetAxis("Horizontal") + transform.forward * Input.GetAxis("Vertical") + Vector3.up * up;
            float speed = flySpeed * (Input.GetKey(KeyCode.LeftShift) || Input.GetKey(KeyCode.RightShift) ? 4f : 1f);
            transform.position += Vector3.ClampMagnitude(move, 1f) * speed * dt;
        }

        private static void LockCursor()
        {
            Cursor.lockState = CursorLockMode.Locked;
            Cursor.visible = false;
        }

        private static void ReleaseCursor()
        {
            Cursor.lockState = CursorLockMode.None;
            Cursor.visible = true;
        }

        // ------------------------------------------------------------------ help overlay

        private void OnGUI()
        {
            if (!showHelp || !Application.isPlaying) return;
            string text = mode == Mode.Watch
                ? "<b>Watch</b> (Tab: free fly)\nLMB drag orbit · wheel zoom · WASD move\n1 top · 2 oblique · 3 street · F junction\nR auto-orbit" +
                  (_autoOrbit ? " (on)" : "") + " · T follow tram" + (_followId != null ? $" ({_followId}, Esc stop)" : "")
                : "<b>Free fly</b> (Tab: watch)\nmouse look · WASD fly · E/Q up/down · Shift fast\nEsc release cursor · click to lock";
            var style = new GUIStyle(GUI.skin.box) { richText = true, alignment = TextAnchor.UpperLeft, wordWrap = true };
            GUI.Box(new Rect(Screen.width - 330, 10, 320, 78), text, style);
        }
    }
}
