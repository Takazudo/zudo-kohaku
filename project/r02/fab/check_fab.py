"""Offline check of the committed manufacturing files. Needs no KiCad, so CI runs it on every change.

The Gerber, drill, BOM and CPL files are read back and compared with contract.json, ring.json and JLCPCB's part library.
"""
import csv
import io
import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import gerber  # noqa: E402
import pack  # noqa: E402
from check_r02 import check, close  # noqa: E402

D = json.loads((HERE.parent / "contract.json").read_text(encoding="utf-8"))
C = json.loads((HERE.parent / "ring/ring.json").read_text(encoding="utf-8"))
LIB = json.loads((HERE / "jlc-library.json").read_text(encoding="utf-8"))
TOOL = json.loads((HERE.parents[2] / "circuit/toolchain/toolchain.json").read_text(encoding="utf-8"))
RING, W, H = "ring/gerber/kohaku-ring-panel", *C["panel"]["size"]
SIDES = {"F_Cu.gtl": "Copper,L1,Top", "B_Cu.gbl": "Copper,L2,Bot", "F_Mask.gts": "Soldermask,Top", "B_Mask.gbs": "Soldermask,Bot",
         "F_Silkscreen.gto": "Legend,Top", "B_Silkscreen.gbo": "Legend,Bot", "Edge_Cuts.gm1": "Profile,NP"}
ART = ("bottom-art", "top-frame")


def load():
    return {p.relative_to(pack.OUT).as_posix(): p.read_text(encoding="utf-8") for p in pack.OUT.rglob("*") if p.is_file()}


def part_of(ref):
    return D["parts"]["CONN" if ref == "J1" else "DIO" if ref == "D13" else "LED" if ref[0] == "D" else "RES"]


def on_panel(radius, degrees):
    """Mechanical polar position to panel coordinates. The panel is seen from below, so x is reversed."""
    a = math.radians(degrees)
    return W / 2 - radius * math.cos(a), H / 2 + radius * math.sin(a)


def polar(point):
    x, y = W / 2 - point[0], point[1] - H / 2
    return math.hypot(x, y), math.degrees(math.atan2(y, x)) % 360


def same(found, wanted, message, tolerance=0.01):
    """Two sets of points agree one to one."""
    left = list(found)
    check(len(left) == len(wanted), f"{message}: {len(left)} found, {len(wanted)} wanted")
    for w in wanted:
        near = min(left, key=lambda p: math.dist(p, w))
        check(math.dist(near, w) <= tolerance, f"{message} at {w}")
        left.remove(near)


def check_files(files):
    want = {f"{RING}-{s}" for s in SIDES} | {f"{RING}-{s}" for s in ("F_Paste.gtp", "PTH.drl", "NPTH.drl")} | {"rules.json"}
    want |= {f"ring/{v}-{s}" for v in D["variants"] if v[0] == "L" for s in ("bom.csv", "cpl.csv", "assembly.svg")}
    want |= {f"{a}-candidate/gerber/{a}-{s}" for a in ART for s in [*SIDES, "NPTH.drl"]}
    want |= {"assembly/exploded.svg", "assembly/section.svg", "parts-list.csv", "cost.csv"}
    check(set(files) == want, f"File set {sorted(set(files) ^ want)}")
    for name, text in files.items():
        if re.search(r"\.g..$", name):
            suffix = name.rsplit("-", 1)[1]
            check(gerber.read(text)["function"] == SIDES.get(suffix, "Paste,Top"), f"{name} layer function")
    rules = json.loads(files["rules.json"])
    check(rules["kicad"] == TOOL["kicad"]["version"], "KiCad version")
    check(len(rules["findings"]) == 5 and not any(rules["findings"].values()), "ERC and DRC findings")


def table(text):
    return list(csv.DictReader(io.StringIO(text)))


def lands(files):
    """Component pads on the copper Gerber by reference and pad number. J1 has two MP pads."""
    out = {}
    for f in gerber.read(files[f"{RING}-F_Cu.gtl"])["flashes"]:
        if f.get("ref"):
            out.setdefault(f["ref"], []).append(f)
    return out


def check_copper(files, pads):
    """Nets and positions on the exported copper itself, not in the KiCad file."""
    electrical = set(D["variants"]["L12"]["fitted"])
    check(electrical <= set(pads), "Every part has pads")
    table_ = D["circuit"]["connections"]
    for ref in electrical:
        nets = table_[ref] if ref in table_ else table_["D1-D12" if ref[0] == "D" else "R1-R12"]
        found = {p["pad"]: p["net"] for p in pads[ref] if p["pad"] != "MP"}
        check(found == {k: v.replace("LEDn", "LED" + ref[1:]) for k, v in nets.items() if k != "MP"}, f"{ref} nets {found}")
    leds, tail = D["placement"]["leds"], D["placement"]["j1"]
    for n in range(1, leds["count"] + 1):
        r, t = polar([sum(p["at"][i] for p in pads[f"D{n}"]) / 2 for i in (0, 1)])
        close(r, leds["padCenterRadius"], f"D{n} radius")
        close(t, leds["firstDeg"] + (n - 1) * leds["pitchDeg"], f"D{n} angle", 0.01)
    pin1, pin2 = (next(p["at"] for p in pads["J1"] if p["pad"] == n) for n in "12")
    check(polar(pin1)[1] > tail["angleDeg"] > polar(pin2)[1], "J1 pin 1 lies at the larger angle")


def check_openings(files, pads):
    joints = [p["at"] for ref in D["variants"]["L12"]["fitted"] for p in pads[ref]]
    check(len(joints) == D["cost"]["jointsPerBoard"], "Joint count")
    paste = gerber.read(files[f"{RING}-F_Paste.gtp"])
    check(not paste["strokes"] and not paste["regions"], "Paste holds only pads")
    same([f["at"] for f in paste["flashes"]], joints, "Paste openings")
    size = lambda f: (f["aperture"][0], tuple(f["aperture"][1]))
    lands_ = {(round(p["at"][0], 3), round(p["at"][1], 3)): size(p) for ref in D["variants"]["L12"]["fitted"] for p in pads[ref]}
    check(all(lands_[(round(f["at"][0], 3), round(f["at"][1], 3))] == size(f) for f in paste["flashes"]), "Paste size equals the land")
    holes = [h[:2] for h in gerber.drills(files[f"{RING}-NPTH.drl"])]
    marks = [p["at"] for ref, ps in pads.items() if ref.startswith(("TP", "FID")) for p in ps]
    check(len(marks) == 6, "Test pads and fiducials")
    for side, wanted in (("F_Mask.gts", joints + marks + holes), ("B_Mask.gbs", holes)):
        mask = gerber.read(files[f"{RING}-{side}"])
        check(not mask["strokes"] and not mask["regions"], f"{side} holds only pads and holes")
        same([f["at"] for f in mask["flashes"]], wanted, f"{side} openings")


def check_drills(files):
    p, s = C["panel"], D["placement"]["screws"]
    hits = gerber.drills(files[f"{RING}-NPTH.drl"])
    pick = lambda d: [h[:2] for h in hits if math.isclose(h[2], d)]
    screws = [on_panel(s["radius"], s["firstDeg"] + k * s["pitchDeg"]) for k in range(s["count"])]
    same(pick(s["hole"]), screws, "Screw holes")
    same(pick(D["assembly"]["requirements"]["toolingHole"]), [(x, H - y) for x, y in p["toolingHoles"]], "Tooling holes")
    b, t = p["mouseBites"], p["tabs"]
    step = math.degrees(b["pitch"] / b["radius"])
    bites = [on_panel(b["radius"], t["firstDeg"] + k * t["pitchDeg"] + (i - (b["count"] - 1) / 2) * step) for k in range(t["count"]) for i in range(b["count"])]
    same(pick(b["drill"]), bites, "Perforations", 0.02)
    check(len(hits) == len(screws) + len(bites) + len(p["toolingHoles"]), "No other unplated hole")
    vias = gerber.drills(files[f"{RING}-PTH.drl"])
    check(len(vias) == 13 and all(math.isclose(v[2], C["copper"]["viaDrill"]) for v in vias), "Vias")


def check_closed(edge, message):
    """Every end of an outline segment meets exactly one other end, to the last digit; an open outline cannot be routed."""
    ends = [q for e in edge for q in (e["from"], e["to"])]
    check(all(ends.count(q) == 2 for q in ends), f"{message} outline is closed")


def check_profile(files):
    edge = gerber.read(files[f"{RING}-Edge_Cuts.gm1"])["strokes"]
    check_closed(edge, "Ring panel")
    ring = D["placement"]["ring"]
    straight = [e for e in edge if not e["centre"]]
    check(len(straight) == 4 and {q for e in straight for q in (e["from"], e["to"])} == {(0, 0), (W, 0), (W, H), (0, H)}, "Panel rectangle")
    centred = [e for e in edge if e["centre"] and math.dist(e["centre"], (W / 2, H / 2)) < 0.005]
    radii = [round(math.dist(e["from"], e["centre"]), 2) for e in centred]
    count, outer = C["panel"]["tabs"]["count"], ring["outsideDiameter"] / 2
    check({r: radii.count(r) for r in radii} == {ring["insideDiameter"] / 2: 2, outer: count, outer + C["panel"]["slotWidth"]: count}, f"Ring outline {radii}")
    check(len(edge) == 4 + len(centred) + 2 * count, "Slot ends")


def check_placement(files, pads):
    """Lay JLCPCB's library footprint on the exported copper by means of the CPL alone, then compare polarity."""
    worst = 0
    for name in ("L12", "L6"):
        bom, cpl = table(files[f"ring/{name}-bom.csv"]), table(files[f"ring/{name}-cpl.csv"])
        check(list(bom[0]) == ["Comment", "Designator", "Footprint", "JLCPCB Part #"], "BOM columns")
        check(list(cpl[0]) == ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"], "CPL columns")
        refs = [r for row in bom for r in row["Designator"].split(",")]
        placed = [row["Designator"] for row in cpl]
        fitted = D["variants"][name]["fitted"]
        check(sorted(refs) == sorted(placed) == sorted(fitted), f"{name} BOM, CPL and contract hold the same parts")
        code = {}
        for row in bom:
            for ref in row["Designator"].split(","):
                part = part_of(ref)
                check((row["Comment"], row["JLCPCB Part #"]) == (part["mpn"], part["lcsc"]), f"{name} {ref} identity")
                code[ref] = part["lcsc"]
        for row in cpl:
            ref, angle = row["Designator"], float(row["Rotation"])
            check(row["Layer"] == "Top" and 0 <= angle < 360, f"{name} {ref} side and rotation")
            part = LIB["parts"][code[ref]]
            low, high = ([f(p["at"][i] + s * p["size"][i] / 2 for p in part["pads"]) for i in (0, 1)] for f, s in ((min, -1), (max, 1)))
            mid = [(a + b) / 2 for a, b in zip(low, high)]
            at = float(row["Mid X"]), float(row["Mid Y"])
            for pad in part["pads"]:
                x, y = gerber.turn((pad["at"][0] - mid[0], pad["at"][1] - mid[1]), angle)
                spot = at[0] + x, at[1] + y
                land = min(pads[ref], key=lambda p: math.dist(p["at"], spot))
                gap = math.dist(land["at"], spot)
                worst = max(worst, gap)
                check(gap < 0.15, f"{name} {ref} library pad {pad['number']} is {gap:.2f} mm from its land")
                n = ref[1:]
                net = {"D13": {"K": "VLED", "A": "BAT+"}, "J1": {"1": "BAT+", "2": "GND"}}.get(ref) or \
                      ({"K": "GND", "A": f"LED{n}_A"} if ref[0] == "D" else {"1": "VLED", "2": f"LED{n}_A"})
                if pad["role"] == "MP":
                    check(land["pad"] == "MP", f"{name} {ref} fixing tab")
                else:
                    check(land["net"] == net[pad["role"]], f"{name} {ref} {pad['role']} lands on {land['net']}")
            if "emits" in part:
                x, y = gerber.turn(part["emits"], angle)
                r = math.dist(at, (W / 2, H / 2))
                check((x * (W / 2 - at[0]) + y * (H / 2 - at[1])) / r > 0.9999, f"{name} {ref} shines at the centre")
    return worst


def check_art(files):
    outer, screws, window = D["mechanical"]["outsideDiameter"] / 2, D["placement"]["screws"], D["mechanical"]["windowDiameter"] / 2
    for a in ART:
        stem = f"{a}-candidate/gerber/{a}"
        layer = {s: gerber.read(files[f"{stem}-{s}"]) for s in SIDES}
        holes = gerber.drills(files[f"{stem}-NPTH.drl"])
        # Seen from above: x to the right, y to the back, centre at (100, -100).
        wanted = [(100 + screws["radius"] * math.cos(t), -100 + screws["radius"] * math.sin(t))
                  for t in (math.radians(screws["firstDeg"] + k * screws["pitchDeg"]) for k in range(screws["count"]))]
        same([h[:2] for h in holes], wanted, f"{a} screw holes")
        check(all(h[2] == screws["hole"] for h in holes), f"{a} hole size")
        circles = [round(math.dist(e["from"], e["centre"]), 2) for e in layer["Edge_Cuts.gm1"]["strokes"] if e["centre"] and math.dist(e["centre"], (100, -100)) < 0.005]
        check(sorted(set(circles)) == ([window, outer] if a == "top-frame" else [outer]), f"{a} outline")
        check_closed(layer["Edge_Cuts.gm1"]["strokes"], a)
        back = layer["B_Cu.gbl"]
        check(not (back["flashes"] or back["strokes"] or back["regions"]), f"{a} back copper is empty")
        same([f["at"] for f in layer["B_Mask.gbs"]["flashes"]], wanted, f"{a} back mask")
        gold, open_ = layer["F_Cu.gtl"], layer["F_Mask.gts"]
        check(len(gold["strokes"]) > 50 and gold["regions"] == open_["regions"], f"{a} artwork")
        reach = max(math.dist(p, (100, -100)) + e["width"] / 2 for e in gold["strokes"] for p in (e["from"], e["to"]))
        check(reach < outer - 0.3, f"{a} gold stays off the board edge")
        lines = {(e["from"], e["to"]) for e in open_["strokes"]}
        check(lines <= {(e["from"], e["to"]) for e in gold["strokes"]}, f"{a} every mask opening has copper below it")


def validate(files):
    check_files(files)
    pads = lands(files)
    check_copper(files, pads)
    check_openings(files, pads)
    check_drills(files)
    check_profile(files)
    worst = check_placement(files, pads)
    check_art(files)
    return worst


if __name__ == "__main__":
    gap = validate(load())
    pack.main(check_only=True)
    print(f"R02 manufacturing files: exported copper, openings, holes, outlines, BOM and CPL match the contract; library pads within {gap:.2f} mm. "
          "JLCPCB placement preview, DFM and physical tests: NOT RUN.")
