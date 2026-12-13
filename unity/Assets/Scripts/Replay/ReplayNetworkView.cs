// The static part of the scene (lane lines, junction outlines, one signal head per TLS link).
// It is built once in the Editor (menu Blinding Lights → Rebuild Network In Scene) and saved in
// ReplayScene, so the network is visible in the Scene view before Play. ReplayPlayer only colours
// the signal heads and moves the vehicles.
using UnityEngine;

namespace BlindingLights.Replay
{
    [DisallowMultipleComponent]
    public class ReplayNetworkView : MonoBehaviour
    {
        [Tooltip("network.json → net_sha256 of the network this view was built from.")]
        public string networkSha256;
        [Tooltip("coordinate_system.origin used for the SUMO → Unity mapping (SUMO metres).")]
        public Vector2 origin;
        [Tooltip("Centre of the controlled junction (mean of the TLS stop lines), Unity space.")]
        public Vector3 junctionCenter;
        [Tooltip("Signal lamp renderer per TLS link index (moves to the lens of the state).")]
        public Renderer[] signalHeads;
        [Tooltip("Ground mark per TLS link index, past the stop line (its shape tells the state).")]
        public MeshFilter[] signalMarks;

        /// <summary>True when this view was built from <paramref name="net"/> with the same origin.</summary>
        public bool Matches(NetworkData net, Vector2 replayOrigin) =>
            net != null &&
            networkSha256 == net.NetSha256 &&
            (origin - replayOrigin).sqrMagnitude < 1e-4f &&
            signalHeads != null && signalHeads.Length == net.StateStringLength;

        /// <summary>Creates a view under <paramref name="parent"/> (lanes, junctions, signal heads).</summary>
        public static ReplayNetworkView Build(NetworkData net, Vector2 origin, Transform parent,
                                              Material lineMaterial, Material signalMaterial, ReplayModelSet models,
                                              string name = "Network")
        {
            var go = new GameObject(name);
            go.transform.SetParent(parent, false);
            var view = go.AddComponent<ReplayNetworkView>();
            view.networkSha256 = net.NetSha256;
            view.origin = origin;

            ReplayVisuals.BuildNetwork(net, origin, go.transform, lineMaterial, models);
            view.signalHeads = ReplayVisuals.BuildSignalHeads(net, origin, go.transform, signalMaterial, models, out view.signalMarks);

            Vector2 sum = Vector2.zero;
            foreach (var l in net.Links) sum += l.StopLine;
            view.junctionCenter = net.Links.Count > 0
                ? SumoCoordinates.ToUnity(sum / net.Links.Count, origin)
                : Vector3.zero;
            return view;
        }

        /// <summary>
        /// Shows a TLS state string (null → grey = no data). Per link: lamp colour AND lamp position (red top,
        /// yellow middle, green bottom), and the ground mark shape, so the state does not depend on colour alone.
        /// </summary>
        public void ShowState(string state)
        {
            if (signalHeads == null) return;
            for (int i = 0; i < signalHeads.Length; i++)
            {
                char ch = state != null && i < state.Length ? state[i] : '?';
                Color c = state != null && i < state.Length ? ReplayVisuals.SignalColor(ch) : Color.gray;
                if (signalHeads[i] != null)
                {
                    ReplayVisuals.SetColor(signalHeads[i], c);
                    signalHeads[i].transform.localPosition = ReplayVisuals.LampPosition(ch);
                }
                if (signalMarks != null && i < signalMarks.Length && signalMarks[i] != null)
                {
                    signalMarks[i].sharedMesh = ReplayVisuals.MarkMesh(ch);
                    ReplayVisuals.SetColor(signalMarks[i].GetComponent<Renderer>(), c);
                }
            }
        }
    }
}
