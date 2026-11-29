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


# Tools whose overall length equals their stickout in Fusion have nothing inside
# the holder. For the kinds Johnathon named (Nov 28: drills, end mills, taps and
# form mills), draw them gripped at twice the shank diameter, keeping the
# stickout, and mark the length as an estimate. Face mills, shell mills, boring
# bars (Kaiser EWN style, right as they are) and every other kind stay as Fusion
# has them. Fixing the length in Fusion and rebuilding replaces the estimate,
# because the rule only fires while overall length equals stickout.
SEAT_KINDS = ("drill", "flat end mill", "ball end mill", "bull nose end mill", "form mill")
SHELL_OVER_IN = 1.25  # an end mill or form mill with a shank wider than this is a shell mill


def seat_in_holder(rec, holder):
    g = rec.get("g", {})
    kind = rec.get("t", "")
    if not (kind in SEAT_KINDS or kind.startswith("tap ")):
        return None
    oal, lb = g.get("OAL"), g.get("LB")
    if not isinstance(oal, (int, float)) or not isinstance(lb, (int, float)) or lb <= 0 or abs(oal - lb) > 1e-6:
        return None
    to_in = 1 / 25.4 if rec.get("u") == "mm" else 1.0
    prof = g.get("profile") if kind == "form mill" else None
    cut = None
    if isinstance(prof, list) and len(prof) > 2:
        top = max(z for _, z in prof)
        if abs(prof[-1][1] - top) > 1e-6 or prof[-1][0] > 1e-6:
            return None  # profile walks back down the axis: a bored, shell-style cutter
        for i in range(len(prof) - 2, 0, -1):
            (r0, z0), (r1, z1) = prof[i - 1], prof[i]
            if r0 > 1e-6 and abs(r0 - r1) < 1e-6 and z1 > z0:
                cut, shank = i, 2 * r0
                break
        if cut is None:
            return None
    else:
        shank = g.get("SFDM") if isinstance(g.get("SFDM"), (int, float)) and g["SFDM"] > 0 else g.get("DC")
    if not isinstance(shank, (int, float)) or shank <= 0:
        return None
    if kind != "drill" and not kind.startswith("tap ") and shank * to_in > SHELL_OVER_IN:
        return None
    grip = 2 * shank
    if holder and holder.get("s"):
        h_len = sum(s[0] for s in holder["s"]) * (25.4 if holder.get("u") == "mm" else 1) / (25.4 if rec.get("u") == "mm" else 1)
        if h_len > 0:
            grip = min(grip, 0.8 * h_len)
    grip = rnd(grip)
    if cut is not None:
        g["profile"] = prof[:cut] + [[r, rnd(z + grip)] for r, z in prof[cut:]]
    g["OAL"] = rnd(lb + grip)
    rec["est"] = 1
    return grip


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

    seated = []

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
            prof = g.get("profile")
            if isinstance(prof, list):
                pts = []
                for p in prof:
                    e = p.get("end") if isinstance(p, dict) else None
                    if isinstance(e, list) and len(e) == 2:
                        pts.append([rnd(e[0]), rnd(e[1])])
                if pts:
                    rec["g"]["profile"] = pts
            href = holder_ref(t.get("holder"))
            grip = seat_in_holder(rec, holders[href] if href is not None else None)
            if grip:
                seated.append((fname, rec["d"] or "(no description)", rec["t"], grip, rec["u"]))
            fix = overrides.get(os.path.splitext(fname)[0], {}).get(rec["id"])
            if fix:
                for k, v in fix.items():
                    if not k.startswith("_"):
                        applied.append((fname, rec["d"], k, rec["g"].get(k), v))
                        rec["g"][k] = rnd(v)
            if text(pp.get("comment")):
                rec["c"] = text(pp.get("comment"))
            sh = t.get("shaft")
            if isinstance(sh, dict) and sh.get("segments"):
                rec["sh"] = segs(sh["segments"])
                if sh.get("unit") in ("millimeters", "inches"):
                    rec["shu"] = "mm" if sh["unit"] == "millimeters" else "in"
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
    for a in seated:
        print("seated: %s | %s | %s | %s %s in the holder (estimated)" % a)
    print(f"{len(seated)} tools seated at an estimated grip")
    for a in applied:
        print("override: %s | %s | %s %s -> %s" % a)


if __name__ == "__main__":
    main()
