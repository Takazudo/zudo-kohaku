"""Offline check of the committed ring boards against contract.json and ring.json. Needs no KiCad.

It reads the saved files, not the generator. ERC, DRC and exports are checked by verify_ring.py.
"""
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from check_r02 import check, close, place  # noqa: E402

D = json.loads((HERE.parent / "contract.json").read_text(encoding="utf-8"))
C = json.loads((HERE / "ring.json").read_text(encoding="utf-8"))
XC, YC = C["sheetCenter"]
TOKEN = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+')


def parse(text):
    stack = [[]]
    for t in TOKEN.findall(text):
        if t == "(":
            stack.append([])
        elif t == ")":
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(t[1:-1] if t[0] == '"' else t)
    return stack[0][0]


def every(node, key):
    return [x for x in node if isinstance(x, list) and x and x[0] == key]


def one(node, key):
    found = every(node, key)
    return found[0] if found else None


def numbers(node):
    return [float(v) for v in node[1:] if re.fullmatch(r"-?[\d.]+", v)]


def polar(x, y):
    """Sheet point to mechanical radius and angle."""
    mx, my = XC - x, YC - y
    return math.hypot(mx, my), math.degrees(math.atan2(my, mx)) % 360


def turn(a, b):
    return (a - b + 180) % 360 - 180


def read(board):
    parts = {}
    for f in every(board, "footprint"):
        props = {p[1]: p[2] for p in every(f, "property")}
        x, y, *angle = numbers(one(f, "at"))
        angle = angle[0] if angle else 0
        a = math.radians(angle)
        pads = []
        for p in every(f, "pad"):
            px, py = numbers(one(p, "at"))[:2]
            net, drill = one(p, "net"), one(p, "drill")
            pads.append({"n": p[1], "type": p[2], "net": net[-1] if net else None, "layers": one(p, "layers")[1:],
                         "size": numbers(one(p, "size")), "drill": numbers(drill)[0] if drill else None,
                         "at": (x + px * math.cos(a) + py * math.sin(a), y - px * math.sin(a) + py * math.cos(a))})
        attr = one(f, "attr") or []
        check(props["Reference"] not in parts, f"Duplicate {props['Reference']}")
        parts[props["Reference"]] = {
            "fp": f[1], "layer": one(f, "layer")[1], "at": (x, y), "angle": angle % 360, "props": props, "attr": attr, "pads": pads,
            "dnp": {one(v, "name")[1] for v in every(f, "variant") if (one(v, "dnp") or ["", "no"])[1] == "yes"}}
    return parts


def nets_for(ref):
    table = D["circuit"]["connections"]
    if ref in C["testPads"]:
        return {"1": C["testPads"][ref]["net"]}
    if ref == "J1":
        return {k: table["J1"][k] for k in "12"}
    if ref == "D13":
        return table["D13"]
    row = table["D1-D12" if ref[0] == "D" else "R1-R12"]
    return {k: v.replace("LEDn", "LED" + ref[1:]) for k, v in row.items()}


def check_parts(parts):
    electrical = set(D["variants"]["L12"]["fitted"])
    placed = {r for r, p in parts.items() if "exclude_from_pos_files" not in p["attr"]}
    check(placed == electrical, "Placed references")
    check({r for r, p in parts.items() if "exclude_from_bom" not in p["attr"]} == electrical, "BOM references")
    check({r for r, p in parts.items() if "L6" in p["dnp"]} == set(D["variants"]["L6"]["dnp"]), "L6 DNP set")
    check(all(p["layer"] == "F.Cu" for p in parts.values()), "Everything is on F.Cu")
    codes = {ref: kind for kind in ("LED", "RES", "DIO", "CONN") for ref in
             ([f"{'D' if kind == 'LED' else 'R'}{n}" for n in range(1, 13)] if kind in ("LED", "RES")
              else ["D13" if kind == "DIO" else "J1"])}
    for ref, kind in codes.items():
        part, props = D["parts"][kind], parts[ref]["props"]
        check((props["MPN"], props["LCSC"]) == (part["mpn"], part["lcsc"]), f"{ref} identity")
    for ref in electrical | set(C["testPads"]):
        want = nets_for(ref)
        for pad in parts[ref]["pads"]:
            if pad["n"] == "MP":
                check(pad["net"].startswith("unconnected-"), "J1 fixing tabs carry no net")
            else:
                check(pad["net"] == want[pad["n"]], f"{ref}.{pad['n']} net {pad['net']}")


def check_places(parts):
    leds, led = D["placement"]["leds"], D["parts"]["LED"]
    for n in range(1, leds["count"] + 1):
        theta = leds["firstDeg"] + (n - 1) * leds["pitchDeg"]
        p = parts[f"D{n}"]
        r, t = polar(*p["at"])
        close(r, leds["padCenterRadius"], f"D{n} radius")
        close(turn(t, theta), 0, f"D{n} angle", 0.01)
        close(turn(p["angle"], 270 - theta), 0, f"D{n} rotation", 0.01)
        for pad in p["pads"]:
            check(pad["size"] == led["padSize"] and pad["type"] == "smd", f"D{n} land")
            x, y = place(led["padCentersLocal"][pad["n"]], leds["padCenterRadius"], theta)
            close(math.dist(pad["at"], (XC - x, YC - y)), 0, f"D{n}.{pad['n']} position")
        cathode, anode = (next(q for q in p["pads"] if q["n"] == n_) for n_ in "12")
        check(turn(polar(*cathode["at"])[1], polar(*anode["at"])[1]) < 0, f"D{n} cathode at the smaller angle")
        near = next(q for q in parts[f"R{n}"]["pads"] if q["n"] == "2")
        far = next(q for q in parts[f"R{n}"]["pads"] if q["n"] == "1")
        check(math.dist(near["at"], anode["at"]) < math.dist(far["at"], anode["at"]), f"R{n} faces D{n}")
    j1, conn = D["placement"]["j1"], D["parts"]["CONN"]
    r, t = polar(*parts["J1"]["at"])
    close(r, j1["footprintOriginRadius"], "J1 radius")
    close(turn(t, j1["angleDeg"]), 0, "J1 angle", 0.01)
    close(turn(parts["J1"]["angle"], 270 - j1["angleDeg"]), 0, "J1 rotation", 0.01)
    pins = {q["n"]: polar(*q["at"]) for q in parts["J1"]["pads"] if q["n"] != "MP"}
    check(turn(pins["1"][1], pins["2"][1]) > 0, "J1 pin 1 at the larger angle")
    check(all(polar(*q["at"])[0] < pins["1"][0] for q in parts["J1"]["pads"] if q["n"] == "MP"), "J1 tails point outwards")
    check(parts["J1"]["fp"].endswith(conn["footprint"]), "J1 footprint")
    s = D["placement"]["screws"]
    for k in range(s["count"]):
        hole = parts[f"H{k + 1}"]
        r, t = polar(*hole["at"])
        close(r, s["radius"], "Screw radius")
        close(turn(t, s["firstDeg"] + k * s["pitchDeg"]), 0, "Screw angle", 0.01)
        check([q["drill"] for q in hole["pads"]] == [s["hole"]] and hole["pads"][0]["type"] == "np_thru_hole", "Screw hole")
    # Values agreed with the mechanics: spacer wall, screw bosses, light path.
    exposed = [(ref, q) for ref, p in parts.items() for q in p["pads"] if q["net"]]
    for ref, q in exposed:
        r, t = polar(*q["at"])
        reach = q["size"][1] / 2 if ref == "J1" else max(q["size"]) / 2
        check(r + (reach if ref in ("J1", "D13") or ref.startswith("TP") else 0.6) <= 69.21, f"{ref} clears the spacer wall")
        check(min(math.dist(q["at"], parts[f"H{k}"]["at"]) for k in range(1, 7)) - max(q["size"]) / 2 > 4.6, f"{ref} clears the screws")
        check(r > leds["emittingFaceRadius"], f"{ref} is behind the emitting faces")


def edges(board):
    shapes = []
    for kind in ("gr_circle", "gr_arc", "gr_rect", "gr_line"):
        for g in every(board, kind):
            if one(g, "layer")[1] == "Edge.Cuts":
                shapes.append((kind, {k[0]: numbers(k) for k in g if isinstance(k, list) and k[0] in ("center", "start", "mid", "end")}))
    return shapes


def check_single(board):
    ring = D["placement"]["ring"]
    found = edges(board)
    check(all(k == "gr_circle" for k, _ in found) and len(found) == 2, "Ring outline is two circles")
    for (_, g), diameter in zip(sorted(found, key=lambda e: math.dist(e[1]["center"], e[1]["end"])),
                                (ring["insideDiameter"], ring["outsideDiameter"])):
        close(math.dist(g["center"], (XC, YC)), 0, "Outline centre")
        close(2 * math.dist(g["center"], g["end"]), diameter, "Outline diameter")
    close(numbers(one(one(board, "general"), "thickness"))[0], ring["thickness"], "Thickness")


def check_panel(board, parts):
    p, need = C["panel"], D["assembly"]["requirements"]
    ring = D["placement"]["ring"]
    r_in, r_out = ring["insideDiameter"] / 2, ring["outsideDiameter"] / 2
    found = edges(board)
    kinds = [k for k, _ in found]
    n = p["tabs"]["count"]
    check(sorted(kinds) == ["gr_arc"] * 4 * n + ["gr_circle", "gr_rect"], "Panel outline")
    bore = next(g for k, g in found if k == "gr_circle")
    # One plain circle: no tab, and so no stub, on the bore next to the acrylic disc.
    close(math.dist(bore["center"], bore["end"]), r_in, "Bore")
    rect = next(g for k, g in found if k == "gr_rect")
    size = [abs(a - b) for a, b in zip(rect["start"], rect["end"])]
    check(size == p["size"] and all(need["panelMm"][0] <= v <= need["panelMm"][1] for v in size), "Panel size")
    close(math.dist([(a + b) / 2 for a, b in zip(rect["start"], rect["end"])], (XC, YC)), 0, "Ring is centred")
    check(min(size) / 2 - r_out - p["slotWidth"] >= need["edgeRailMin"], "Rail width")
    ends, tips = [], []
    for k, g in found:
        if k == "gr_arc":
            radii = [polar(*g[m])[0] for m in ("start", "mid", "end")]
            if max(radii) - min(radii) < 0.01:
                check(min(abs(radii[0] - r) for r in (r_out, r_out + p["slotWidth"])) < 0.005, "Slot radius")
            else:
                close(radii[1], r_out + p["slotWidth"] / 2, "Slot end", 0.01)
                tips.append(g["mid"])
                ends.append(((g["start"][0] + g["end"][0]) / 2, (g["start"][1] + g["end"][1]) / 2))
    bites = [q for ref, q in parts.items() if ref.startswith("MB")]
    b = p["mouseBites"]
    check(len(bites) == n * b["count"], "Perforation count")
    for i, hole in enumerate(bites):
        r, t = polar(*hole["at"])
        close(r, b["radius"], "Perforation radius")
        check(hole["pads"][0]["drill"] == b["drill"], "Perforation drill")
        check(min(math.dist(hole["at"], o["at"]) for o in bites if o is not hole) - b["drill"] >= 0.3, "Web between perforations")
        check(min(math.dist(hole["at"], e) for e in ends) - p["slotWidth"] / 2 - b["drill"] / 2 >= 0.25, "Web to the slot end")
        for ref, part in parts.items():
            if "exclude_from_pos_files" not in part["attr"]:
                check(min(math.dist(hole["at"], q["at"]) for q in part["pads"]) > 5, f"{ref} is away from the tabs")
    for k in range(n):
        theta = p["tabs"]["firstDeg"] + k * p["tabs"]["pitchDeg"]
        near = sorted(tips, key=lambda q: abs(turn(polar(*q)[1], theta)))[:2]
        close(math.dist(*near), p["tabs"]["neck"], "Tab neck", 0.02)
    x0, y0 = min(rect["start"][0], rect["end"][0]), min(rect["start"][1], rect["end"][1])
    marks = [q for ref, q in parts.items() if ref.startswith("FID")]
    check(len(marks) == len(p["fiducials"]) >= 3, "Fiducials")
    for m in marks:
        x, y = m["at"][0] - x0, m["at"][1] - y0
        check(min(x, y, size[0] - x, size[1] - y) >= need["fiducialCenterToPanelEdge"] - 0.001, "Fiducial to edge")
        check(polar(*m["at"])[0] > r_out + p["slotWidth"] + 1, "Fiducial is on the frame")
        check(m["pads"][0]["size"][0] == need["fiducialCopperDiameter"], "Fiducial copper")
    check(all(q["pads"][0]["drill"] == need["toolingHole"] for ref, q in parts.items() if ref.startswith("TH")), "Tooling holes")


def copper(board):
    """Tracks, vias and zone outlines without identifiers. Fills are compared by area: their points differ by nanometres."""
    def clean(x):
        return tuple(clean(i) for i in x if not (isinstance(i, list) and i and i[0] in ("uuid", "filled_polygon"))) if isinstance(x, list) else x
    return sorted(repr(clean(x)) for k in ("segment", "arc", "via", "zone") for x in every(board, k))


def fill_area(board):
    total = {}
    for z in every(board, "zone"):
        for poly in every(z, "filled_polygon"):
            pts = [numbers(xy) for xy in every(one(poly, "pts"), "xy")]
            area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))) / 2
            layer = one(poly, "layer")[1]
            total[layer] = total.get(layer, 0) + area
    return total


def check_copper(board):
    c = C["copper"]
    vias = every(board, "via")
    check(len(vias) == 13 and all(numbers(one(v, "drill")) == [c["viaDrill"]] for v in vias), "Vias")
    zones = [z for z in every(board, "zone") if one(z, "filled_polygon")]
    layers = {one(z, "layer")[1] for z in zones}
    check(layers == {"F.Cu", "B.Cu"}, "Ground fills are saved")
    for z in zones:
        for poly in every(z, "filled_polygon"):
            for xy in every(one(poly, "pts"), "xy"):
                r, _ = polar(*numbers(xy))
                check(58.5 <= r <= c["gndOuterRadius"] + 0.02, "Ground copper stays inside the ring")


def main():
    single = parse((HERE / "kicad/kohaku-ring.kicad_pcb").read_text(encoding="utf-8"))
    panel = parse((HERE / "kicad/kohaku-ring-panel.kicad_pcb").read_text(encoding="utf-8"))
    a, b = read(single), read(panel)
    for parts in (a, b):
        check_parts(parts)
        check_places(parts)
    check_single(single)
    check_panel(panel, b)
    check_copper(single)
    check(copper(single) == copper(panel), "The panel carries the same copper as the ring")
    left, right = fill_area(single), fill_area(panel)
    check(left.keys() == right.keys() and all(abs(left[k] - right[k]) < 0.5 for k in left), f"Ground fill area {left} {right}")
    check({r: p for r, p in b.items() if not r.startswith(("MB", "FID", "TH"))} == a, "The panel carries the same parts as the ring")
    print("R02 ring boards: parts, nets, positions, outline, tabs and fiducials match the contract. Physical testing: NOT RUN.")


if __name__ == "__main__":
    main()
