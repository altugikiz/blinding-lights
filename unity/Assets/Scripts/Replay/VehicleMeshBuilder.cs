// Turns a multi-part vehicle model into one mesh with the exact size of the replay vehicle:
// width and length match width_m and length_m, the origin is the centre of the box on the ground.
// One mesh per (model, size) keeps a vehicle at one renderer, which matters at 3x demand.
using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace BlindingLights.Replay
{
    public static class VehicleMeshBuilder
    {
        /// <summary>
        /// Merges <paramref name="model"/> and scales it to width × length (metres). The height follows
        /// the width scale, so cars keep their proportions in front view (the replay has no height).
        /// Road wheels are moved with the body but not stretched, so they stay round.
        /// </summary>
        public static Mesh Build(GameObject model, float width, float length, Material overrideMaterial, out Material[] materials)
        {
            var filters = model.GetComponentsInChildren<MeshFilter>(true);
            Bounds bounds = ModelBounds(filters);
            float sx = width / Mathf.Max(bounds.size.x, 1e-4f);
            float sz = length / Mathf.Max(bounds.size.z, 1e-4f);
            float sy = sx;
            var toOrigin = Matrix4x4.Translate(new Vector3(-bounds.center.x, -bounds.min.y, -bounds.center.z));
            var stretch = Matrix4x4.Scale(new Vector3(sx, sy, sz));

            var parts = new Dictionary<Material, List<CombineInstance>>();
            var order = new List<Material>();
            foreach (var filter in filters)
            {
                Mesh mesh = filter.sharedMesh;
                if (mesh == null) continue;
                Matrix4x4 local = toOrigin * filter.transform.localToWorldMatrix;
                Matrix4x4 matrix = stretch * local;
                if (IsRoadWheel(filter.name))
                {
                    Vector3 centre = local.MultiplyPoint3x4(mesh.bounds.center);
                    matrix = Matrix4x4.Translate(stretch.MultiplyPoint3x4(centre)) *
                             Matrix4x4.Scale(new Vector3(sx, sy, sy)) *
                             Matrix4x4.Translate(-centre) * local;
                }

                var renderer = filter.GetComponent<Renderer>();
                for (int sub = 0; sub < mesh.subMeshCount; sub++)
                {
                    Material material = overrideMaterial;
                    if (material == null && renderer != null && renderer.sharedMaterials.Length > 0)
                        material = renderer.sharedMaterials[Mathf.Min(sub, renderer.sharedMaterials.Length - 1)];
                    if (material == null) material = ReplayVisuals.DefaultMaterial;
                    if (!parts.TryGetValue(material, out var list))
                    {
                        parts[material] = list = new List<CombineInstance>();
                        order.Add(material);
                    }
                    list.Add(new CombineInstance { mesh = mesh, subMeshIndex = sub, transform = matrix });
                }
            }

            // One submesh per material.
            var perMaterial = new CombineInstance[order.Count];
            for (int i = 0; i < order.Count; i++)
            {
                var merged = new Mesh { indexFormat = IndexFormat.UInt32 };
                merged.CombineMeshes(parts[order[i]].ToArray(), true, true);
                perMaterial[i] = new CombineInstance { mesh = merged, transform = Matrix4x4.identity };
            }
            var result = new Mesh { name = model.name + " (replay size)", indexFormat = IndexFormat.UInt32, hideFlags = HideFlags.DontSave };
            result.CombineMeshes(perMaterial, false, false);
            result.RecalculateBounds();
            foreach (var p in perMaterial) ReplayVisuals.DestroyObject(p.mesh);

            materials = order.ToArray();
            return result;
        }

        /// <summary>"wheel-front-left" etc. A spare wheel ("wheel-back" on the SUV) belongs to the body and stretches with it.</summary>
        private static bool IsRoadWheel(string part) =>
            part.StartsWith("wheel", StringComparison.OrdinalIgnoreCase) &&
            (part.EndsWith("left", StringComparison.OrdinalIgnoreCase) || part.EndsWith("right", StringComparison.OrdinalIgnoreCase));

        /// <summary>Fallback without a model: a plain box on the ground.</summary>
        public static Mesh BuildBox(float width, float height, float length)
        {
            var probe = GameObject.CreatePrimitive(PrimitiveType.Cube);
            var mesh = new Mesh { name = "Vehicle box", hideFlags = HideFlags.DontSave };
            mesh.CombineMeshes(new[]
            {
                new CombineInstance
                {
                    mesh = probe.GetComponent<MeshFilter>().sharedMesh,
                    transform = Matrix4x4.TRS(new Vector3(0f, height * 0.5f, 0f), Quaternion.identity, new Vector3(width, height, length)),
                },
            });
            ReplayVisuals.DestroyObject(probe);
            return mesh;
        }

        private static Bounds ModelBounds(MeshFilter[] filters)
        {
            var b = new Bounds();
            bool first = true;
            foreach (var f in filters)
            {
                if (f.sharedMesh == null) continue;
                Matrix4x4 m = f.transform.localToWorldMatrix;
                Bounds mb = f.sharedMesh.bounds;
                for (int i = 0; i < 8; i++)
                {
                    var corner = mb.center + Vector3.Scale(mb.extents, new Vector3((i & 1) * 2 - 1, (i & 2) - 1, (i & 4) / 2 - 1));
                    Vector3 p = m.MultiplyPoint3x4(corner);
                    if (first) { b = new Bounds(p, Vector3.zero); first = false; }
                    else b.Encapsulate(p);
                }
            }
            return b;
        }
    }
}
