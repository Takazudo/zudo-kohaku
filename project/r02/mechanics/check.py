"""Check the R02 mechanics: contract agreement, interference, service movements, tolerances and committed files.

Usage: check.py [--write]. --write refreshes out/ and out/report.json before checking.
"""
import itertools
import json
import math
import sys
import tempfile
from pathlib import Path

import cadquery as cq
import ezdxf

sys.path.insert(0, str(Path(__file__).resolve().parent))
import artwork
import build
import model as m
import tolerance

build.fix_hash_seed()
OUT = m.HERE / "out"
failures = []


def check(label, ok, detail=""):
    print(f"{'ok  ' if ok else 'FAIL'} {label}{f': {detail}' if detail != '' else ''}")
    if not ok:
        failures.append(label)


def clash(a, b):
    return a.val().intersect(b.val()).Volume()


def gap(a, b):
    return a.val().distance(b.val())


def swept(shape, vector, steps):
    """Clash volume at each step of a straight move."""
    return [shape.translate(tuple(v * i / steps for v in vector)) for i in range(steps + 1)]


def solid_list(path):
    return sorted((round(s.Volume(), 3), *(round(v, 3) + 0.0 for v in s.Center().toTuple())) for s in cq.importers.importStep(str(path)).solids().vals())


shapes = m.parts()
report = {"note": "check.py --write が生成。公称形状と仮定した公差による計算で、現物の測定ではない。", "units": "mm", "tolerances": tolerance.calculate(m.C, m.P), "clearances": {}, "volumesMm3": {}}
clear = report["clearances"]

# Heights and plan positions.
check("stack height", math.isclose(m.BODY_TOP, 23.8, abs_tol=1e-9), m.BODY_TOP)
acrylic = m.C["mechanical"]["acrylic"]
check("ring height", math.isclose(m.RING_BOTTOM, m.C["placement"]["ring"]["bottomZ"], abs_tol=1e-9), m.RING_BOTTOM)
check("disc rests on the support pads", math.isclose(m.ART_TOP + m.P["spacer"]["support"]["height"], acrylic["bottomZ"], abs_tol=1e-9))
check("header end agrees with the contract", math.isclose(shapes["j1-header"].val().BoundingBox().zmin, m.OPENING["headerEndZ"], abs_tol=1e-6))
check("plug end agrees with the contract", math.isclose(shapes["j1-plug"].val().BoundingBox().zmin, m.OPENING["matedEndZ"], abs_tol=1e-6))
for name in m.MADE:
    value = shapes[name].val()
    check(f"{name} is one valid solid", value.isValid() and len(value.Solids()) == 1)
    report["volumesMm3"][name] = round(value.Volume(), 1)

guide = m.C["mechanical"]["lightGuide"]
for key, name in {"windowMarginBelow": "LEDの発光窓の下端から円板の下面まで", "windowMarginAbove": "円板の上面からLEDの発光窓の上端まで", "topGap": "円板の上面から上枠の下面まで"}.items():
    check(f"contract {key} agrees", math.isclose(guide[key], report["tolerances"][name]["nominal"], abs_tol=1e-6), guide[key])

# Static interference between every pair.
bad = [(a, b, round(v, 3)) for a, b in itertools.combinations(shapes, 2) if (v := clash(shapes[a], shapes[b])) > 0.02]
check("no interference between any two parts", not bad, bad or f"{math.comb(len(shapes), 2)} pairs")
# The same test must be able to fail.
check("control: a disc moved 0.6 mm hits the ring", clash(shapes["acrylic"].translate((0.6, 0, 0)), shapes["ring"]) > 0.02)
check("control: a holder moved 1 mm sideways hits its rail", clash(shapes["holder"].translate((1, 0, 0)), shapes["case"]) > 0.02)

clear["円板とリング"] = gap(shapes["acrylic"], shapes["ring"])
clear["円板とLED"] = gap(shapes["acrylic"], shapes["leds"])
clear["円板と上枠"] = gap(shapes["acrylic"], shapes["top-frame"])
clear["スペーサーとLED・はんだ"] = gap(shapes["spacer"], shapes["leds"])
clear["スペーサーとJ1"] = gap(shapes["spacer"], shapes["j1-header"])
clear["底絵基板の開口とJ1"] = gap(shapes["bottom-art"], shapes["j1-header"])
clear["配線と筐体"] = gap(shapes["wires"], shapes["case"])
clear["つまみと窓"] = gap(shapes["lever"], shapes["case"])
clear["J1プラグと筐体"] = gap(shapes["j1-plug"], shapes["case"])
clear["底ぶたと配線"] = gap(shapes["lid"], shapes["wires"])
for name, least in {"円板とリング": 0.49, "円板とLED": 0.89, "円板と上枠": 0.79, "スペーサーとLED・はんだ": 0.8, "スペーサーとJ1": 1.0, "底絵基板の開口とJ1": 1.0, "配線と筐体": 0.2, "つまみと窓": 1.0, "J1プラグと筐体": 1.5, "底ぶたと配線": 2.0}.items():
    clear[name] = round(clear[name], 3)
    check(f"clearance {name} >= {least}", clear[name] >= least, clear[name])

# B's reserved zones on the ring's lower face: nothing but the wall, the bosses and J1 may come within 4 mm of the ring there.
zone = m.tube(60.6, 69.15, m.RING_BOTTOM - 4, m.RING_BOTTOM - 0.001)
for a in m.SCREW_ANGLES:
    zone = zone.cut(m.cyl(4.6, 0, 30, *m.at(m.SCREWS["radius"], a)))
check("component zone of the ring is empty", clash(zone, shapes["spacer"]) < 0.02)

# Holder at both ends of its drawing tolerance, and the lever through its assumed travel.
t = m.C["batteryHolder"]["body"]["tolerance"]
for grow in ((t, t, t), (-t, -t, -t)):
    body = m.holder(grow)
    check(f"holder {grow[0]:+} mm fits", clash(body, shapes["case"]) < 0.02 and clash(body, shapes["lid"]) < 0.02)
sweep = cq.Workplane(obj=cq.Compound.makeCompound([m.lever(m.LEVER_OFF_X + d).val() for d in (0, 1, 2, 3, 3.8)]))
check("lever may travel up to 3.8 mm", clash(sweep, shapes["case"]) < 0.02)
check("control: 6 mm of travel would hit", clash(m.lever(m.LEVER_OFF_X + 6), shapes["case"]) > 0.02)

# Service: lid off, holder out, plug out. The optical stack is never opened.
fixed = [shapes[n] for n in ("case", "bottom-art", "spacer", "ring")]
moving_lid = [s for s in swept(shapes["lid"], (0, 0, -12), 12)]
check("lid comes off downwards", max(clash(s, o) for s in moving_lid for o in (shapes["case"], shapes["holder"], shapes["wires"])) < 0.02)
big = m.holder((t, t, t)).union(m.lever(m.LEVER_OFF_X))
forward = m.H["leverProtrusion"] + 0.3
path = swept(big, (0, -forward, 0), 4) + [s.translate((0, -forward, 0)) for s in swept(big, (0, 0, -16), 16)]
check("largest holder slides forward and lifts out", max(clash(s, shapes["case"]) for s in path) < 0.02, f"{forward:.1f} mm forward")
check("control: the lever blocks a straight lift", max(clash(s, shapes["case"]) for s in swept(big, (0, 0, -6), 6)) > 0.02)
check("plug pulls straight down with the lid off", max(clash(s, o) for s in swept(shapes["j1-plug"], (0, 0, -14), 14) for o in fixed) < 0.02)
housing, well = m.J1_PART["matingHousing"], m.P["j1Well"]
clear["プラグの左右の工具すき間（片側）"] = round((well["tangential"] - housing["width"]) / 2, 3)
clear["プラグの露出高さ"] = round(m.OPENING["headerEndZ"] - m.OPENING["matedEndZ"], 3)
r = m.J1["bodyCenterRadius"]
half = housing["width"] / 2
jaws = [m.polar_box(r - 1.5, r + 1.5, 2.5, 0, 2, m.CASE_TOP - 0.05).translate((0, side * (half + 1.25), 0)).rotate((0, 0, 0), (0, 0, 1), m.J1["angleDeg"]) for side in (1, -1)]
check("3 x 2.5 mm plier jaws reach both sides of the plug", all(clash(j, o) < 0.02 for j in jaws for o in fixed + [shapes["wires"].cut(m.cyl(4, 0, 30, *m.at(r, m.J1["angleDeg"])))]))

# Wires.
_, route = m.wire_route()
lead = m.C["batteryHolder"]["lead"]
report["wire"] = {"routePlan": round(route, 1), "riseToPlug": round(m.OPENING["matedEndZ"] - (m.HOLDER_TOP + m.HOLDER_BOTTOM) / 2, 1), "leadShortest": lead["length"] - lead["tolerance"]}
report["wire"]["slackShortest"] = round(report["wire"]["leadShortest"] - report["wire"]["routePlan"] - report["wire"]["riseToPlug"], 1)
check("shortest lead reaches the plug with slack", 3 <= report["wire"]["slackShortest"] <= 25, report["wire"])

# Shading: no straight line in the radial plane from an LED window may pass under the disc.
ledge = m.P["spacer"]["ledge"]
low = m.RING_BOTTOM - m.C["parts"]["LED"]["windowHeightFromBoard"][1]
high = m.RING_BOTTOM - m.C["parts"]["LED"]["windowHeightFromBoard"][0]
face, rim, edge = m.LEDS["emittingFaceRadius"], ledge["outsideRadius"], acrylic["diameter"] / 2
shelf = m.ART_TOP + ledge["height"]
# Steepest ray that misses the disc's lower edge, extended to the ledge's outer rim.
at_rim = high + (acrylic["bottomZ"] - high) * (face - rim) / (face - edge)
check("ledge stops light passing below the disc", at_rim < shelf, f"ray at z {at_rim:.2f}, ledge top {shelf:.2f}")

for name in ("電池ケースを押すスポンジの圧縮率（%）", "電池ケースを背面へ押すスポンジの圧縮率（%）"):
    value = report["tolerances"][name]
    check(f"{name} stays between 5 and 65", 5 <= value["min"] and value["max"] <= 65, value)
check("top pads sit above the support pads", m.P["foamTop"]["anglesDeg"] == m.P["spacer"]["support"]["anglesDeg"])

for name, value in report["tolerances"].items():
    print("     ", name, value)
need = {"LEDの発光窓の下端から円板の下面まで": 0, "円板の上面からLEDの発光窓の上端まで": 0, "円板の上面から上枠の下面まで": 0, "つまみの先が壁の外面から出る量": 0.5, "円板と位置決めの半径すき間（最もきつい場合）": 0, "円板がリング内周に当たったときのLED発光面との残り": 0, "ケース側面のすき間（片側）": 0,
        "つまみのON側に動かせる幅": 2, "つまみのOFF側の余裕": 0.5, "つまみの上の余裕": 0.3, "つまみの下の余裕": 0.3, "上のねじの先端がナットから出る長さ": 0, "上のねじの先端から底ぶたまで": 0,
        "底ぶたのねじがナットにかかる長さ": 1.0, "底ぶたのねじの先端から底絵基板まで": 0.5, "底ぶたを外すときのねじの逃げ代": -0.5}
for name, least in need.items():
    check(f"worst case {name} >= {least}", report["tolerances"][name]["worst"] >= least, report["tolerances"][name]["worst"])

# Engraving stays inside the window and clear of the disc's edge.
koi = artwork.koi_pair()
reach = max(math.hypot(x, y) for x, y in koi.points())
report["engravingRadius"] = round(reach, 2)
check("engraving inside the visible window", reach < m.WINDOW - 2 and reach < edge - m.P["acrylic"]["edgeToEngravingMin"], f"{reach:.2f}")

if "--write" in sys.argv:
    build.main(OUT)
    (OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
with tempfile.TemporaryDirectory() as temp:
    build.main(Path(temp))
    fresh = {p.name: p.read_bytes() for p in Path(temp).iterdir()}
    solids = [solid_list(folder / "assembly.step") for folder in (Path(temp), OUT)]
    fresh["report.json"] = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode()
committed = {p.name: p.read_bytes() for p in OUT.iterdir()} if OUT.exists() else {}
check("out/ holds exactly the generated files", set(fresh) == set(committed), sorted(set(fresh) ^ set(committed)))
# OCC orders the assembly's colours differently on every run, so that one file is compared by its solids.
check("assembly.step holds the same solids as a rebuild", solids[0] == solids[1], f"{len(solids[0])} solids")
stale = [n for n in fresh if n != "assembly.step" and fresh[n] != committed.get(n)]
check("other committed files match a rebuild byte for byte", not stale, stale)
for name in m.MADE:
    back = cq.importers.importStep(str(OUT / f"{name}.step")).val()
    check(f"{name}.step round trip", abs(back.Volume() - shapes[name].val().Volume()) < 1e-2)
doc = ezdxf.readfile(OUT / "acrylic-engraving-side.dxf")
space = doc.modelspace()
cut = list(space.query('CIRCLE[layer=="CUT"]'))
lines, fills = (len(space.query(f'LWPOLYLINE[layer=="{n}"]')) for n in ("ENGRAVE_LINE", "ENGRAVE_FILL"))
check("DXF: one cut circle in mm, all engraving", doc.units == 4 and len(cut) == 1 and math.isclose(cut[0].dxf.radius, edge) and (lines, fills) == (len(koi.strokes), len(koi.fills)), f"{lines} lines, {fills} fills")
check("DXF engraving side is mirrored", math.isclose(next(iter(space.query('LWPOLYLINE[layer=="ENGRAVE_FILL"]')))[0][0], -koi.fills[0][0][0], abs_tol=1e-9))

print(f"{len(failures)} failure(s). Geometry only: strength, drop, battery safety, light and fit are NOT RUN.")
sys.exit(bool(failures))
