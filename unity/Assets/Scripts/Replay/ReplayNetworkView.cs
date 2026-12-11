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
        [Tooltip("Signal head renderer per TLS link index.")]
        public Renderer[] signalHeads;

        /// <summary>True when this view was built from <paramref name="net"/> with the same origin.</summary>
        public bool Matches(NetworkData net, Vector2 replayOrigin) =>
            net != null &&
            networkSha256 == net.NetSha256 &&
            (origin - replayOrigin).sqrMagnitude < 1e-4f &&
            signalHeads != null && signalHeads.Length == net.StateStringLength;

        /// <summary>Creates a view under <paramref name="parent"/> (lanes, junctions, signal heads).</summary>
        public static ReplayNetworkView Build(NetworkData net, Vector2 origin, Transform parent,
                                              Material lineMaterial, Material signalMaterial, string name = "Network")
        {
            var go = new GameObject(name);
            go.transform.SetParent(parent, false);
            var view = go.AddComponent<ReplayNetworkView>();
            view.networkSha256 = net.NetSha256;
            view.origin = origin;

            ReplayVisuals.BuildNetwork(net, origin, go.transform, lineMaterial);
            view.signalHeads = ReplayVisuals.BuildSignalHeads(net, origin, go.transform, signalMaterial);

            Vector2 sum = Vector2.zero;
            foreach (var l in net.Links) sum += l.StopLine;
            view.junctionCenter = net.Links.Count > 0
                ? SumoCoordinates.ToUnity(sum / net.Links.Count, origin)
                : Vector3.zero;
            return view;
        }

        /// <summary>Colours every head from a TLS state string (null → grey = no data).</summary>
        public void ShowState(string state)
        {
            if (signalHeads == null) return;
            for (int i = 0; i < signalHeads.Length; i++)
            {
                if (signalHeads[i] == null) continue;
                Color c = state != null && i < state.Length ? ReplayVisuals.SignalColor(state[i]) : Color.gray;
                ReplayVisuals.SetColor(signalHeads[i], c);
            }
        }
    }
}
