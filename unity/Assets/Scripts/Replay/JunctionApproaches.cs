// Groups the TLS links by approach for the signal panel: four road approaches and two tram directions,
// each with its through / left / right / U-turn links. Everything is derived from network.json and
// tls_links.json: the side comes from the direction of the incoming lane, the street name from the axis
// (phases.json names phase 0 "Meltem through" = east-west, phase 2 "Baha Sürelsan through" = north-south).
using System.Collections.Generic;
using UnityEngine;

namespace BlindingLights.Replay
{
    public sealed class JunctionApproach
    {
        public string EdgeId;
        public bool IsTram;
        public string Side;             // side the traffic comes from: "north", "east", "south", "west"
        public string Street;
        /// <summary>Link indices per direction letter of tls_links.json: s, l, r, t.</summary>
        public readonly Dictionary<string, List<int>> Links = new Dictionary<string, List<int>>();

        public string Name => IsTram ? $"Tram from {Side}" : $"{Street} from {Side}";

        /// <summary>State of one direction: a state character, '*' when its links differ, '-' when it has no link, '?' without data.</summary>
        public char StateOf(string direction, string state)
        {
            if (!Links.TryGetValue(direction, out var links) || links.Count == 0) return '-';
            if (state == null) return '?';
            char result = '\0';
            foreach (int i in links)
            {
                char c = i < state.Length ? state[i] : '?';
                if (result == '\0') result = c;
                else if (result != c) return '*';
            }
            return result;
        }

        public static List<JunctionApproach> FromNetwork(NetworkData net)
        {
            var byEdge = new Dictionary<string, JunctionApproach>();
            var result = new List<JunctionApproach>();
            foreach (var link in net.Links)
            {
                if (!net.Lanes.TryGetValue(link.IncomingLane, out var lane) || lane.Shape.Length < 2) continue;
                if (!byEdge.TryGetValue(lane.EdgeId, out var a))
                {
                    Vector2 d = lane.Shape[lane.Shape.Length - 1] - lane.Shape[lane.Shape.Length - 2];
                    bool eastWest = Mathf.Abs(d.x) > Mathf.Abs(d.y);
                    a = new JunctionApproach
                    {
                        EdgeId = lane.EdgeId,
                        IsTram = lane.IsTramTrack,
                        // Travelling towards -x (west) means coming from the east, and so on.
                        Side = eastWest ? (d.x < 0f ? "east" : "west") : (d.y < 0f ? "north" : "south"),
                        Street = eastWest ? "Meltem" : "Baha S.",
                    };
                    byEdge[lane.EdgeId] = a;
                    result.Add(a);
                }
                if (!a.Links.TryGetValue(link.Direction, out var list)) a.Links[link.Direction] = list = new List<int>();
                list.Add(link.Index);
            }
            // Roads first (Meltem, then Baha Sürelsan), trams last.
            result.Sort((p, q) =>
            {
                int c = p.IsTram.CompareTo(q.IsTram);
                if (c == 0) c = string.CompareOrdinal(q.Street, p.Street);
                return c != 0 ? c : string.CompareOrdinal(p.Side, q.Side);
            });
            return result;
        }
    }
}
