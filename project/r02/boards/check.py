"""Check the decorative boards inside the pinned KiCad: rebuild, DRC, Gerber, drill, gold area and gaps.

Usage: check.py [report.json]. Run through circuit/toolchain/kicad.sh. Digital checks only; nothing here is a manufacturing approval.
"""
import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import pcbnew

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import generate as g

failures = []


def check(label, ok, detail=""):
    print(f"{'ok  ' if ok else 'FAIL'} {label}{f': {detail}' if detail != '' else ''}")
    if not ok:
        failures.append(label)


def run(*args):
    return subprocess.run(["kicad-cli", *map(str, args)], capture_output=True, text=True)


def drc(path, out):
    result = run("pcb", "drc", "--severity-all", "--exit-code-violations", "--format", "json", "-o", out, path)
    data = json.loads(out.read_text())
    return result.returncode, data["violations"] + data["unconnected_items"]


def point_gap(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    t = 0 if n == 0 else max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def crosses(a, b, c, d):
    side = lambda p, q, r: (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def narrowest(art):
    """Smallest copper gap between strokes that do not touch. DRC does not test copper without a net against itself."""
    shapes = [(w, list(zip(p, p[1:] + (p[:1] if closed else [])))) for w, p, closed in art.strokes] + [(0, list(zip(p, p[1:] + p[:1]))) for p in art.fills]
    boxes = [(min(p[0] for s in seg for p in s), max(p[0] for s in seg for p in s), min(p[1] for s in seg for p in s), max(p[1] for s in seg for p in s)) for _, seg in shapes]
    best = 9.0
    for i, (wi, si) in enumerate(shapes):
        for j in range(i):
            wj, sj = shapes[j]
            reach, a, b = 1.2, boxes[i], boxes[j]
            if a[0] > b[1] + reach or b[0] > a[1] + reach or a[2] > b[3] + reach or b[2] > a[3] + reach:
                continue
            near = 9.0
            for p, q in si:
                for r, s in sj:
                    if min(r[0], s[0]) > max(p[0], q[0]) + reach or min(p[0], q[0]) > max(r[0], s[0]) + reach or min(r[1], s[1]) > max(p[1], q[1]) + reach or min(p[1], q[1]) > max(r[1], s[1]) + reach:
                        continue
                    near = min(near, 0 if crosses(p, q, r, s) else min(point_gap(p, r, s), point_gap(q, r, s), point_gap(r, p, q), point_gap(s, p, q)))
            space = near - (wi + wj) / 2 - 2 * g.MASK_OVERLAP
            if space > 0:
                best = min(best, space)
            elif near > 0.02 and space > -0.02:
                best = 0
    return best


def gold_area(board, layer):
    """Union area in mm2 of everything drawn on a layer."""
    shape = pcbnew.SHAPE_POLY_SET()
    for item in board.GetDrawings():
        if item.IsOnLayer(layer) and item.GetClass() == "PCB_SHAPE":
            item.TransformShapeToPolygon(shape, layer, 0, 5000, pcbnew.ERROR_INSIDE)
    shape.Simplify()
    return shape.Area() / 1e12


art = {"bottom-art": g.artwork.water(), "top-frame": g.artwork.frame(g.SCREWS["radius"], g.SCREW_ANGLES, g.LED_ANGLES, g.WINDOW, g.OUTER)}
summary = {"kicad": pcbnew.Version(), "note": "boards/check.py が生成。デジタル検査だけで、外観と製造可否は未確認。"}
with tempfile.TemporaryDirectory() as temp:
    temp = Path(temp)
    g.main(temp / "fresh")
    for path in sorted(p for p in (temp / "fresh").rglob("*") if p.is_file()):
        name = path.relative_to(temp / "fresh")
        check(f"{name} matches the generator", (HERE / name).exists() and (HERE / name).read_bytes() == path.read_bytes())
    # A copy is tested, so KiCad's side files never land in the repository.
    for name in ("bottom-art", "top-frame"):
        source = temp / "fresh" / name / f"{name}.kicad_pcb"
        code, issues = drc(source, temp / f"{name}.json")
        check(f"{name} DRC", code == 0 and not issues, f"{len(issues)} items")
        board = pcbnew.LoadBoard(str(source))
        out = temp / f"{name}-fab"
        out.mkdir()
        run("pcb", "export", "gerbers", "--layers", "F.Cu,B.Cu,F.Mask,B.Mask,F.SilkS,B.SilkS,Edge.Cuts", "-o", f"{out}/", source)
        run("pcb", "export", "drill", "--excellon-separate-th", "-o", f"{out}/", source)
        gerbers = [p for p in out.iterdir() if p.suffix.startswith(".g") and p.suffix != ".gbrjob"]
        check(f"{name} Gerber layers", len(gerbers) == 7, len(gerbers))
        drill = next(out.glob("*-NPTH.drl")).read_text()
        hits = re.findall(r"^X(-?[\d.]+)Y(-?[\d.]+)$", drill, re.M)
        want = sorted((round(g.CENTRE + x, 2), round(-(g.CENTRE - y), 2)) for x, y in (g.artwork.polar(g.SCREWS["radius"], a) for a in g.SCREW_ANGLES))
        got = sorted((round(float(x), 2), round(float(y), 2)) for x, y in hits)
        check(f"{name} drill: six 3.4 mm holes at the contract positions", "C3.400" in drill and len(got) == 6 and all(math.dist(a, b) < 0.02 for a, b in zip(got, want)))
        copper = [t.GetClass() for t in board.GetTracks()] + [z for z in board.Zones()]
        check(f"{name} has no tracks, zones or back copper", not copper and gold_area(board, pcbnew.B_Cu) == 0)
        box = board.GetBoardEdgesBoundingBox()
        check(f"{name} outline", abs(pcbnew.ToMM(box.GetWidth()) - 142.1) < 0.02 and abs(pcbnew.ToMM(box.GetHeight()) - 142.1) < 0.02, "142 mm plus the line width")
        gold, face = gold_area(board, pcbnew.F_Mask), math.pi * g.OUTER**2 - (math.pi * g.WINDOW**2 if name == "top-frame" else 0)
        share = 100 * gold / face
        check(f"{name} exposed gold below JLCPCB's 30 % surcharge line", 0 < share < 30, f"{gold:.0f} mm2, {share:.1f} % of the face")
        space = narrowest(art[name])
        check(f"{name} copper gaps", space >= 0.2, f"{space:.2f} mm")
        width = min(w for w, _, _ in art[name].strokes)
        summary[name] = {"drc": 0 if not issues else len(issues), "exposedGoldMm2": round(gold, 1), "exposedGoldPercentOfFace": round(share, 1), "narrowestCopperGapMm": round(space, 3), "narrowestGoldLineMm": width}
    # The rule check must be able to fail: put gold on the board edge.
    broken = temp / "fresh/top-frame/top-frame.kicad_pcb"
    text = broken.read_text()
    broken.write_text(text.replace("(embedded_fonts no)\n)", '(gr_line (start 170.9 90) (end 170.9 110) (stroke (width 0.3) (type solid)) (layer "F.Cu") (uuid "00000000-0000-4000-8000-000000000001"))\n(embedded_fonts no)\n)'))
    code, issues = drc(broken, temp / "broken.json")
    check("control: gold on the board edge fails DRC", code != 0 and any(i["type"] == "copper_edge_clearance" for i in issues))

if len(sys.argv) > 1:
    Path(sys.argv[1]).write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"{len(failures)} failure(s).")
sys.exit(bool(failures))
