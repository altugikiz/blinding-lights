"""
schema_check.py (branch replay-export) — dependency-free JSON Schema (subset) validator + replay
folder validator. The repo venv has no `jsonschema`; this implements the subset of Draft-2020-12
used by replay/schema/ (type, required, const, enum, pattern, properties, additionalProperties,
items, minItems/maxItems, patternProperties, minimum). It is used by record_episode.py (built-in
validation) and validate_replay.py (standalone, for the Unity team).
"""
from __future__ import annotations
import json, re, gzip, csv, hashlib
from pathlib import Path

_TYPES = {"object": dict, "array": list, "string": str, "number": (int, float),
          "integer": int, "boolean": bool, "null": type(None)}


def _type_ok(val, t):
    if t == "integer":
        return isinstance(val, int) and not isinstance(val, bool)
    if t == "number":
        return isinstance(val, (int, float)) and not isinstance(val, bool)
    if t == "boolean":
        return isinstance(val, bool)
    return isinstance(val, _TYPES[t])


def validate_json(inst, schema, path="$", errors=None):
    if errors is None:
        errors = []
    t = schema.get("type")
    if t is not None:
        ts = t if isinstance(t, list) else [t]
        if not any(_type_ok(inst, x) for x in ts):
            errors.append(f"{path}: type {type(inst).__name__} not in {ts}")
            return errors
    if "const" in schema and inst != schema["const"]:
        errors.append(f"{path}: const expected {schema['const']!r} got {inst!r}")
    if "enum" in schema and inst not in schema["enum"]:
        errors.append(f"{path}: {inst!r} not in enum {schema['enum']}")
    if "pattern" in schema and isinstance(inst, str) and not re.search(schema["pattern"], inst):
        errors.append(f"{path}: {inst!r} does not match pattern {schema['pattern']}")
    if "minimum" in schema and isinstance(inst, (int, float)) and inst < schema["minimum"]:
        errors.append(f"{path}: {inst} < minimum {schema['minimum']}")
    if isinstance(inst, dict):
        for req in schema.get("required", []):
            if req not in inst:
                errors.append(f"{path}: missing required '{req}'")
        props = schema.get("properties", {})
        patt = schema.get("patternProperties", {})
        addl = schema.get("additionalProperties", True)
        for k, v in inst.items():
            if k in props:
                validate_json(v, props[k], f"{path}.{k}", errors)
            else:
                matched = False
                for pat, ps in patt.items():
                    if re.search(pat, k):
                        validate_json(v, ps, f"{path}.{k}", errors); matched = True
                if not matched and addl is False:
                    errors.append(f"{path}: additional property '{k}' not allowed")
    if isinstance(inst, list):
        if "minItems" in schema and len(inst) < schema["minItems"]:
            errors.append(f"{path}: {len(inst)} < minItems {schema['minItems']}")
        if "maxItems" in schema and len(inst) > schema["maxItems"]:
            errors.append(f"{path}: {len(inst)} > maxItems {schema['maxItems']}")
        if "items" in schema:
            for i, el in enumerate(inst):
                validate_json(el, schema["items"], f"{path}[{i}]", errors)
    return errors


def _sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _csv_header(path):
    op = gzip.open if str(path).endswith(".gz") else open
    with op(path, "rt", newline="", encoding="utf-8") as f:
        return next(csv.reader(f))


def _iter_csv(path):
    op = gzip.open if str(path).endswith(".gz") else open
    with op(path, "rt", newline="", encoding="utf-8") as f:
        r = csv.DictReader(f)
        for row in r:
            yield row


def validate_folder(replay_dir, netdir, full=True):
    """Return a list of problems (empty = valid). Checks schemas, CSV headers, sha256,
    time continuity, signal-string length vs TLS links, lane existence in network.json."""
    replay_dir = Path(replay_dir); netdir = Path(netdir)
    schemadir = Path(__file__).resolve().parent/"schema"
    problems = []

    def load_schema(name):
        return json.load(open(schemadir/name, encoding="utf-8"))

    # manifest + metrics JSON
    man_path = replay_dir/"manifest.json"
    if not man_path.exists():
        return [f"missing manifest.json in {replay_dir}"]
    manifest = json.load(open(man_path, encoding="utf-8"))
    problems += [f"manifest.json {e}" for e in validate_json(manifest, load_schema("manifest.schema.json"))]
    met_path = replay_dir/"metrics.json"
    if met_path.exists():
        metrics = json.load(open(met_path, encoding="utf-8"))
        problems += [f"metrics.json {e}" for e in validate_json(metrics, load_schema("metrics.schema.json"))]

    # CSV headers vs schema x-columns
    for fname, sch in [("vehicles.csv.gz", "vehicles.schema.json"),
                       ("signals.csv.gz", "signals.schema.json"),
                       ("events.csv", "events.schema.json")]:
        p = replay_dir/fname
        if not p.exists():
            problems.append(f"missing {fname}"); continue
        want = load_schema(sch)["x-columns"]
        got = _csv_header(p)
        if got != want:
            problems.append(f"{fname} header {got} != {want}")

    # manifest files[] sha256
    for fe in manifest.get("files", []):
        p = replay_dir/fe["name"]
        if not p.exists():
            problems.append(f"manifest lists missing file {fe['name']}"); continue
        got = _sha256(p)
        if got != fe["sha256"]:
            problems.append(f"sha256 mismatch {fe['name']}: manifest {fe['sha256'][:12]} != {got[:12]}")

    # network + tls links
    net = json.load(open(netdir/"network.json", encoding="utf-8"))
    problems += [f"network.json {e}" for e in validate_json(net, load_schema("network.schema.json"))]
    lane_ids = {l["id"] for l in net["lanes"]}
    tls = json.load(open(netdir/"tls_links.json", encoding="utf-8"))
    problems += [f"tls_links.json {e}" for e in validate_json(tls, load_schema("tls_links.schema.json"))]
    n_links = tls["n_links"]
    if tls["state_string_length"] != n_links:
        problems.append(f"tls state_string_length {tls['state_string_length']} != n_links {n_links}")

    # signals: state length == n_links, time continuity, phase values
    sig = replay_dir/"signals.csv.gz"
    if sig.exists():
        prev_t = None
        for row in _iter_csv(sig):
            if len(row["state"]) != n_links:
                problems.append(f"signals t={row['t']} state length {len(row['state'])} != {n_links}")
                break
            t = int(row["t"])
            if prev_t is not None and t != prev_t + 1:
                problems.append(f"signals time discontinuity: {prev_t} -> {t}")
                break
            prev_t = t

    # vehicles: every lane_id exists in network.json; time monotonic non-decreasing
    veh = replay_dir/"vehicles.csv.gz"
    if veh.exists():
        bad_lanes = set(); prev_t = None; disc = False
        for row in _iter_csv(veh):
            if row["lane_id"] not in lane_ids and not row["lane_id"].startswith(":"):
                bad_lanes.add(row["lane_id"])
            t = int(row["t"])
            if prev_t is not None and t < prev_t:
                disc = True
            prev_t = t
        # internal lanes (":") may be absent if net exported withInternal; check membership too
        bad_lanes = {l for l in bad_lanes if l not in lane_ids}
        if bad_lanes:
            problems.append(f"vehicles reference {len(bad_lanes)} lane(s) not in network.json: {sorted(bad_lanes)[:5]}")
        if disc:
            problems.append("vehicles time went backwards")
    return problems


if __name__ == "__main__":
    import sys
    rd = sys.argv[1] if len(sys.argv) > 1 else "."
    nd = sys.argv[2] if len(sys.argv) > 2 else str(Path(__file__).resolve().parent/"network")
    probs = validate_folder(rd, nd)
    print("VALID" if not probs else f"INVALID ({len(probs)} problems)")
    for p in probs:
        print("  -", p)
    sys.exit(0 if not probs else 1)
