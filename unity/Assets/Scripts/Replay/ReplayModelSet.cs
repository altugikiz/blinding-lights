// The models and materials the viewer uses. One asset (Assets/Models/ReplayModelSet.asset) is created
// and filled by the editor menu Blinding Lights → Set Up Models. Every field may be empty: the viewer
// then falls back to plain boxes and runtime materials, so a missing model never hides replay data.
// Visual only: nothing here changes positions, sizes or signal states, which come from the replay.
using UnityEngine;

namespace BlindingLights.Replay
{
    [CreateAssetMenu(menuName = "Blinding Lights/Replay Model Set")]
    public class ReplayModelSet : ScriptableObject
    {
        [Header("Vehicles (front = +Z; scaled to length_m × width_m of the replay)")]
        [Tooltip("One of these is chosen per passenger vehicle from a hash of its id, so it is the same in every run.")]
        public GameObject[] passengerModels;
        public GameObject emergencyModel;
        public GameObject tramModel;
        [Tooltip("Replaces the imported materials of the passenger and emergency models (shared colour map, GPU instancing).")]
        public Material vehicleMaterial;

        [Header("Signals")]
        [Tooltip("Traffic light housing with its lenses facing +X.")]
        public GameObject signalHousing;
        public Material signalHousingMaterial;
        public Material lensOffMaterial;
        public Material poleMaterial;

        [Header("Ground")]
        public Material roadMaterial;
        public Material tramBedMaterial;
        public Material railMaterial;
        public Material groundMaterial;
        [Tooltip("Line material with a dash texture, for lane separators.")]
        public Material dashMaterial;

        [Header("Decoration (not replay data)")]
        [Tooltip("Street lamp with its arm towards -Z, placed along the roads. Decoration only: no real lamp positions.")]
        public GameObject streetLamp;
        public Material decorationMaterial;

        /// <summary>The model for one vehicle, or null when a box must be drawn. <paramref name="variant"/> identifies it for pooling.</summary>
        public GameObject ModelFor(VehicleKind kind, string vehicleId, out int variant)
        {
            variant = 0;
            switch (kind)
            {
                case VehicleKind.Tram: return tramModel;
                case VehicleKind.Emergency: return emergencyModel;
                case VehicleKind.Passenger:
                    if (passengerModels == null || passengerModels.Length == 0) return null;
                    variant = (int)(StableHash(vehicleId) % (uint)passengerModels.Length);
                    return passengerModels[variant];
                default: return null;
            }
        }

        /// <summary>FNV-1a. string.GetHashCode is not guaranteed to be the same between runs.</summary>
        public static uint StableHash(string s)
        {
            uint h = 2166136261;
            foreach (char c in s) h = unchecked((h ^ c) * 16777619);
            // Final mix: the low bits of FNV alone are weak for ids that differ only in their last digits.
            h ^= h >> 16;
            h = unchecked(h * 0x85ebca6b);
            return h ^ (h >> 13);
        }
    }
}
