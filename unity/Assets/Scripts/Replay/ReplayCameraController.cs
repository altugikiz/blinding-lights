// Simple map camera: WASD / arrow keys pan, mouse wheel zooms, right mouse button drag rotates,
// F re-frames the controlled junction. Uses the legacy Input Manager (Project Settings →
// Player → Active Input Handling = Input Manager, the default of this project).
using UnityEngine;

namespace BlindingLights.Replay
{
    [RequireComponent(typeof(Camera))]
    public class ReplayCameraController : MonoBehaviour
    {
        public ReplayPlayer player;
        public float panSpeed = 120f;        // metres per second at distance 150 m
        public float zoomSpeed = 60f;
        public float rotateSpeed = 3f;
        public float minDistance = 10f;
        public float maxDistance = 1500f;

        [Tooltip("Start view: distance (m) from the junction and pitch (deg) of the camera.")]
        public float startDistance = 180f;
        public float startPitch = 60f;

        private Vector3 _pivot;
        private float _distance;
        private float _yaw;
        private float _pitch;
        private bool _framed;

        private void LateUpdate()
        {
            if (!_framed && player != null && player.Data != null) Frame();

            if (Input.GetKeyDown(KeyCode.F)) Frame();

            float scale = _distance / 150f;
            var flatForward = Quaternion.Euler(0f, _yaw, 0f) * Vector3.forward;
            var flatRight = Quaternion.Euler(0f, _yaw, 0f) * Vector3.right;
            _pivot += (flatRight * Input.GetAxis("Horizontal") + flatForward * Input.GetAxis("Vertical"))
                      * panSpeed * scale * Time.unscaledDeltaTime;

            _distance = Mathf.Clamp(_distance - Input.GetAxis("Mouse ScrollWheel") * zoomSpeed * scale * 10f, minDistance, maxDistance);

            if (Input.GetMouseButton(1))
            {
                _yaw += Input.GetAxis("Mouse X") * rotateSpeed;
                _pitch = Mathf.Clamp(_pitch - Input.GetAxis("Mouse Y") * rotateSpeed, 10f, 89f);
            }

            Apply();
        }

        /// <summary>Points the camera at the controlled junction from the start distance and pitch.</summary>
        public void Frame()
        {
            _pivot = player != null ? player.ControlledJunctionCenter() : Vector3.zero;
            _distance = startDistance;
            _pitch = startPitch;
            _yaw = 0f;
            _framed = player != null && player.Data != null;
            Apply();
        }

        private void Apply()
        {
            var rot = Quaternion.Euler(_pitch, _yaw, 0f);
            transform.SetPositionAndRotation(_pivot - rot * Vector3.forward * _distance, rot);
        }
    }
}
