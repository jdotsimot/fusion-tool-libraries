#!/usr/bin/env python3
"""Build tools-data.js for the tool assembly viewer from Fusion tool library exports.

Usage: python3 build_data.py <folder with Fusion .json libraries> [output .json]

If overrides.json sits next to this script, its fixes are applied on top of the
libraries (library name -> first 8 characters of the tool guid -> geometry fields).

Reads every *.json Fusion tool library in the folder, keeps only what the viewer
needs (no feeds/speeds presets, guids, links), dedupes holders that many tools
share, and writes one small JS file that sets window.TOOL_DATA.
Standard library only, no installs.
"""
import json
import os
import sys
import datetime

KEEP_GEOM = [
    "DC", "DCX", "LCF", "LB", "OAL", "SFDM", "NOF", "RE", "SIG", "TA", "TP",
    "shoulder-length", "shoulder-diameter", "tip-diameter", "tip-length",
    "tip-offset", "thread-profile-angle", "HAND",
]


def rnd(x):
    if isinstance(x, bool):
        return x
    if isinstance(x, (int, float)):
        v = round(float(x), 5)
        return int(v) if v == int(v) else v
    return x


def segs(lst):
    out = []
    for s in lst or []:
        try:
            out.append([rnd(s.get("height", 0)), rnd(s.get("lower-diameter", 0)),
                        rnd(s.get("upper-diameter", 0))])
        except AttributeError:
            continue
    return out


def text(v):
    return (v or "").strip() if isinstance(v, str) else ""


def main():
    src = sys.argv[1]
    out_path = sys.argv[2] if len(sys.argv) > 2 else "tools-data.json"
    ov_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "overrides.json")
    overrides = {}
    if os.path.exists(ov_path):
        with open(ov_path, encoding="utf-8") as f:
            overrides = {k: v for k, v in json.load(f).items() if not k.startswith("_")}
    applied = []
    holders, holder_index = [], {}
    libraries = []
    skipped = []

    def holder_ref(h):
        if not isinstance(h, dict) or not h.get("segments"):
            return None
        rec = {
            "d": text(h.get("description")),
            "p": text(h.get("product-id")),
            "v": text(h.get("vendor")),
            "u": "mm" if h.get("unit") == "millimeters" else "in",
            "s": segs(h.get("segments")),
        }
        if isinstance(h.get("gaugeLength"), (int, float)):
            rec["gl"] = rnd(h["gaugeLength"])
        key = json.dumps(rec, sort_keys=True)
        if key not in holder_index:
            holder_index[key] = len(holders)
            holders.append(rec)
        return holder_index[key]

    for fname in sorted(os.listdir(src)):
        if not fname.lower().endswith(".json"):
            continue
        path = os.path.join(src, fname)
        try:
            with open(path, encoding="utf-8") as f:
                lib = json.load(f)
        except (OSError, ValueError) as e:
            skipped.append((fname, "whole file", str(e)))
            continue
        tools = []
        for i, t in enumerate(lib.get("data", [])):
            if not isinstance(t, dict):
                continue
            ttype = text(t.get("type"))
            rec = {
                "t": ttype,
                "d": text(t.get("description")),
                "id": text(t.get("guid"))[:8] or f"{i}",
            }
            if ttype == "holder":
                href = holder_ref(t)
                if href is None:
                    skipped.append((fname, rec["d"], "holder has no segments"))
                    continue
                rec["h"] = href
                tools.append(rec)
                continue
            g = t.get("geometry") or {}
            if not isinstance(g.get("DC"), (int, float)):
                skipped.append((fname, rec["d"], "no cutting diameter"))
                continue
            pp = t.get("post-process") or {}
            rec.update({
                "n": pp.get("number"),
                "u": "mm" if t.get("unit") == "millimeters" else "in",
                "p": text(t.get("product-id")),
                "v": text(t.get("vendor")),
                "m": text(t.get("BMC")),
                "g": {k: rnd(g[k]) for k in KEEP_GEOM if k in g and g[k] not in (None, "")},
            })
            fix = overrides.get(os.path.splitext(fname)[0], {}).get(rec["id"])
            if fix:
                for k, v in fix.items():
                    if not k.startswith("_"):
                        applied.append((fname, rec["d"], k, rec["g"].get(k), v))
                        rec["g"][k] = rnd(v)
            if text(pp.get("comment")):
                rec["c"] = text(pp.get("comment"))
            prof = g.get("profile")
            if isinstance(prof, list):
                pts = []
                for p in prof:
                    e = p.get("end") if isinstance(p, dict) else None
                    if isinstance(e, list) and len(e) == 2:
                        pts.append([rnd(e[0]), rnd(e[1])])
                if pts:
                    rec["g"]["profile"] = pts
            sh = t.get("shaft")
            if isinstance(sh, dict) and sh.get("segments"):
                rec["sh"] = segs(sh["segments"])
                if sh.get("unit") in ("millimeters", "inches"):
                    rec["shu"] = "mm" if sh["unit"] == "millimeters" else "in"
            href = holder_ref(t.get("holder"))
            if href is not None:
                rec["h"] = href
            tools.append(rec)
        libraries.append({"name": os.path.splitext(fname)[0], "tools": tools})

    data = {
        "generated": datetime.date.today().isoformat(),
        "libraries": libraries,
        "holders": holders,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"), ensure_ascii=False)
    n = sum(len(l["tools"]) for l in libraries)
    print(f"{len(libraries)} libraries, {n} entries, {len(holders)} distinct holders -> {out_path} "
          f"({os.path.getsize(out_path)/1024:.0f} KB)")
    for s in skipped:
        print("skipped:", *s)
    for a in applied:
        print("override: %s | %s | %s %s -> %s" % a)


if __name__ == "__main__":
    main()
