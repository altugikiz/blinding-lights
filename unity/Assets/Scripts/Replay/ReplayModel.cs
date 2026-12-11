// In-memory model of the replay data contract v1.0 (replay/CONTRACT.md).
// Field names follow the contract; all positions are kept in SUMO network metres
// (x = east, y = north) and converted to Unity space only at render time (SumoCoordinates).
using System.Collections.Generic;
using UnityEngine;

namespace BlindingLights.Replay
{
    public enum VehicleKind { Passenger, Tram, Emergency, Unknown }

    /// <summary>network.json → lanes[]</summary>
    public sealed class LaneInfo
    {
        public string Id;
        public string EdgeId;
        public int Index;               // 0 = rightmost
        public string[] Allow;          // empty = "all but disallowed"
        public float SpeedLimitMs;
        public float WidthM;
        public float LengthM;           // SUMO lane length (may differ from the drawn shape length)
        public Vector2[] Shape;         // centre-line polyline, SUMO metres
        public bool IsInternal;         // junction-internal lane (id starts with ':')
        public bool IsTramTrack;        // listed in network.json → tram_tracks

        // Derived: cumulative polyline length at each shape point.
        public float[] Cumulative;
        public float ShapeLength;
    }

    /// <summary>network.json → junctions[]</summary>
    public sealed class JunctionInfo
    {
        public string Id;
        public string Type;
        public Vector2 Center;
        public Vector2[] Shape;
    }

    /// <summary>tls_links.json → links[]: character i of the TLS state string drives link i.</summary>
    public sealed class TlsLink
    {
        public int Index;
        public string IncomingLane;
        public string OutgoingLane;
        public string ViaLane;
        public string Direction;        // s, l, r, t (see tls_links.json → direction_legend)
        public Vector2 StopLine;
    }

    /// <summary>The shared network/ folder: network.json + tls_links.json + phases.json.</summary>
    public sealed class NetworkData
    {
        public string FolderPath;
        public string ContractVersion;
        public string NetSha256;        // network.json → net_sha256 (identifies the SUMO network export)
        public Vector2 Origin;          // coordinate_system.origin = convBoundary (xmin, ymin)
        public readonly Dictionary<string, LaneInfo> Lanes = new Dictionary<string, LaneInfo>();
        // Derived: lanes whose start touches this lane's end (geometric connection, see ReplayKinematics).
        public readonly Dictionary<string, List<LaneInfo>> Successors = new Dictionary<string, List<LaneInfo>>();
        // Derived cache: lane-to-lane paths found by ReplayKinematics (null = no path within the search depth).
        public readonly Dictionary<(string, string), LaneInfo[]> PathCache = new Dictionary<(string, string), LaneInfo[]>();
        public readonly List<JunctionInfo> Junctions = new List<JunctionInfo>();
        public readonly List<KeyValuePair<string, Vector2>> StopLines = new List<KeyValuePair<string, Vector2>>();

        public string TlsId;
        public int StateStringLength;
        public readonly List<TlsLink> Links = new List<TlsLink>();

        public readonly Dictionary<string, string> GreenPhaseNames = new Dictionary<string, string>();
    }

    /// <summary>One row of vehicles.csv.gz.</summary>
    public struct VehicleSample
    {
        public string Id;
        public VehicleKind Kind;
        public float LengthM;
        public float WidthM;
        public Vector2 Position;        // x, y (SUMO network metres)
        public float AngleDeg;          // SUMO heading: 0 = north, clockwise
        public float SpeedMs;
        public string LaneId;
        public float LanePosM;
        public string EdgeId;
        public int Signals;             // SUMO signals bitmask, -1 if unavailable
    }

    /// <summary>One row of signals.csv.gz.</summary>
    public struct SignalSample
    {
        public bool Present;
        public string State;            // TLS state string, one char per tls link
        public string Phase;            // "0" | "1" | "2" | "yellow" | "allred"
        public int SecondsInState;
    }

    /// <summary>One row of events.csv.</summary>
    public struct ReplayEvent
    {
        public int T;
        public string Type;
        public string Ids;
        public string Details;
    }

    /// <summary>One per-replay folder (one episode).</summary>
    public sealed class ReplayData
    {
        public string FolderPath;

        // manifest.json
        public string ContractVersion;
        public string Scenario;
        public string ControllerName;
        public long Seed;
        public string Density;
        public bool AmbulanceEnabled;
        public float StepLengthS;
        public Vector2 Origin;
        public int T0;                  // time_range_s[0]
        public int T1;                  // time_range_s[1]

        // Integrity: false if any manifest.files[] sha256 does not match (contract: replay is invalid).
        public bool IntegrityChecked;
        public bool IntegrityOk;
        public readonly List<string> IntegrityProblems = new List<string>();

        // Frames[t - T0] = all vehicles present at second t; FrameIndex[t - T0] maps id → array index.
        public VehicleSample[][] Frames;
        public Dictionary<string, int>[] FrameIndex;

        // Signals[t - T0]
        public SignalSample[] Signals;

        // Sorted by T.
        public readonly List<ReplayEvent> Events = new List<ReplayEvent>();

        public int FrameCount => T1 - T0 + 1;
    }
}
