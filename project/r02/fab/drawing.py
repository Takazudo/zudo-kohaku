"""Draw the assembly SVGs: part placement for L12 and L6, the exploded view and one section. Run with cad-python.sh.

Usage: drawing.py [output directory]. Placement reads the exported Gerber and CPL, so build_fab.py must run first.
"""
import csv
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "mechanics")]
import cadquery as cq  # noqa: E402
import gerber  # noqa: E402
import model as m  # noqa: E402

INK, SOFT, RED, BLUE = "#1a1a1a", "#8a8a8a", "#c0261c", "#1f5fa8"
NOTE = "試作設計。製造承認ではなく、実機の試験は全てNOT RUN。"


def text(x, y, value, size, colour=INK, anchor="start", turn=0):
    spin = f' transform="rotate({turn:.1f} {x:.2f} {y:.2f})"' if turn else ""
    return f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size}" fill="{colour}" text-anchor="{anchor}"{spin}>{value}</text>'


def line(a, b, width=0.2, colour=INK, dash=""):
    return f'<path d="M{a[0]:.2f} {a[1]:.2f}L{b[0]:.2f} {b[1]:.2f}" stroke="{colour}" stroke-width="{width}"{f" stroke-dasharray={chr(34)}{dash}{chr(34)}" if dash else ""}/>'


def save(path, width, height, title, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width * 4}" height="{height * 4}" fill="none" '
                    f'font-family="Noto Sans CJK JP, Hiragino Sans, Yu Gothic, sans-serif"><title>{title}</title><rect width="{width}" height="{height}" fill="#fff"/>\n'
                    + "\n".join(body) + "\n</svg>\n", encoding="utf-8")


def placement(out, name):
    """Parts of one variant on the F.Cu side. Polarity comes from the nets on the exported copper, not from the CPL."""
    base = "kohaku-ring-panel"
    copper = gerber.read((out / f"ring/gerber/{base}-F_Cu.gtl").read_text())
    edge = gerber.read((out / f"ring/gerber/{base}-Edge_Cuts.gm1").read_text())
    fitted = {r["Designator"] for r in csv.DictReader((out / f"ring/{name}-cpl.csv").open())}
    size, top = 160, 14
    flip = lambda p: (p[0], top + size - p[1])
    body = [text(4, 6, f"Kohaku R02 照明リング 部品配置 {name}（{len(fitted)}点）", 4.6),
            text(4, 11, "F.Cu面（部品面）から見た図。完成品ではこの面が下を向く。", 3, SOFT)]
    for e in edge["strokes"]:
        a, b = flip(e["from"]), flip(e["to"])
        if e["centre"]:
            r = math.dist(e["from"], e["centre"])
            # KiCad draws these arcs clockwise with y up, which is clockwise on the page too.
            v, w = ((p[0] - e["centre"][0], p[1] - e["centre"][1]) for p in (e["from"], e["to"]))
            sweep = (math.degrees(math.atan2(v[1], v[0]) - math.atan2(w[1], w[0]))) % 360
            body.append(f'<path d="M{a[0]:.3f} {a[1]:.3f}A{r:.3f} {r:.3f} 0 {int(sweep > 180)} 1 {b[0]:.3f} {b[1]:.3f}" stroke="{INK}" stroke-width=".25"/>')
        else:
            body.append(line(a, b, 0.25))
    holes = gerber.drills((out / f"ring/gerber/{base}-NPTH.drl").read_text())
    body += [f'<circle cx="{x:.3f}" cy="{flip((x, y))[1]:.3f}" r="{d / 2}" stroke="{SOFT}" stroke-width=".2"/>' for x, y, d in holes]
    pads = {}
    for f in copper["flashes"]:
        if f.get("ref", "")[:1] in ("D", "R", "J"):
            pads.setdefault(f["ref"], []).append(f)
    centre = (size / 2, top + size / 2)
    for ref, lands in sorted(pads.items()):
        on = ref in fitted
        colour = INK if on else SOFT
        for p in lands:
            kind, v = p["aperture"]
            # A rotated rectangle carries its size and angle; a rounded one carries its four corners.
            if kind == "RotRect":
                corners = [gerber.turn((i * v[0] / 2, j * v[1] / 2), v[2]) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            elif kind == "RoundRect":
                corners = list(zip(v[1:9:2], v[2:9:2]))
            else:
                raise ValueError(f"{ref}: unexpected land {kind}")
            pts = [flip((p["at"][0] + x, p["at"][1] + y)) for x, y in corners]
            mark = (ref[0] == "D" and p["pad"] == "1") or (ref == "J1" and p["pad"] == "1")
            fill = (RED if mark else "#d9d9d9") if on else "#fff"
            body.append(f'<polygon points="{" ".join(f"{x:.2f},{y:.2f}" for x, y in pts)}" fill="{fill}" stroke="{colour}" stroke-width=".15"/>')
        mid = [sum(p["at"][i] for p in lands) / len(lands) for i in (0, 1)]
        x, y = flip(mid)
        away = math.dist((x, y), centre)
        ux, uy = (x - centre[0]) / away, (y - centre[1]) / away
        reach = {"D": -3.6, "R": 4.0, "J": -8.5}[ref[0]] if ref != "D13" else 5.2
        body.append(text(x + ux * reach, y + uy * reach + 1, ref, 2.8, colour, "middle"))
        if ref[0] == "D" and ref != "D13" and on:
            tip = (x - ux * 9, y - uy * 9)
            body.append(line((x - ux * 6.2, y - uy * 6.2), tip, 0.3, BLUE))
            body += [line(tip, (tip[0] + ux * 1.2 + s * uy * 0.8, tip[1] + uy * 1.2 - s * ux * 0.8), 0.3, BLUE) for s in (1, -1)]
    legend = [("向きの確認", INK), ("赤 = D1〜D13はカソード（K）、J1は1番（BAT+）", RED), ("青い矢印 = LEDが光る向き。全て中心を向く", BLUE)]
    if name == "L6":
        legend.append(("灰色 = 実装しない（偶数番のDとR）", SOFT))
    body += [text(centre[0], centre[1] - 8 + 6 * i, t, 3.2, c, "middle") for i, (t, c) in enumerate(legend)]
    body += [text(4, top + size + 6, "番号ではなく極性で照合する。JLCPCB側のライブラリでは、LEDのパッド番号が逆になっている。", 3), text(4, top + size + 11, NOTE, 3, SOFT)]
    save(out / f"ring/{name}-assembly.svg", size, top + size + 14, f"Kohaku R02 {name} 部品配置", body)


LEVELS = {"feet": -116, "lid": -98, "holder": -70, "lever": -70, "wires": -70, "case": 14, "j1-plug": 14, "bottom-art": 48, "spacer": 66, "acrylic": 88, "leds": 108, "j1-header": 108, "ring": 108, "top-frame": 126}
CALLS = [("top-frame", "上枠基板（候補）"), ("ring", "照明リング。部品面は下"), ("acrylic", "アクリル円板（候補）。彫刻は下面"), ("spacer", "スペーサー"), ("bottom-art", "底絵基板（候補）"),
         ("case", "筐体"), ("holder", "電池ケースと電線（仮形状）"), ("lid", "底ぶた"), ("feet", "ゴム足 4個")]


def exploded(out, shapes):
    # Turn the model instead of the camera, so that the lamp's axis stays vertical on the page.
    spin, tilt = 28, 32
    lifted = {n: shapes[n].val().moved(cq.Location(cq.Vector(0, 0, z))) for n, z in LEVELS.items()}
    moved = {n: s.rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), spin).rotate(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), tilt - 90) for n, s in lifted.items()}
    raw = cq.exporters.getSVG(cq.Compound.makeCompound(list(moved.values())),
                              opts={"projectionDir": (0, 0, 1), "showHidden": False, "showAxes": False, "width": 100, "height": None, "marginLeft": 0, "marginTop": 0})
    paths = re.findall(r'<path d="([^"]+)"', raw)
    points = [tuple(map(float, p)) for d in paths for p in re.findall(r"(-?[\d.]+(?:e-?\d+)?),(-?[\d.]+(?:e-?\d+)?)", d)]
    low, high = [min(p[i] for p in points) for i in (0, 1)], [max(p[i] for p in points) for i in (0, 1)]
    put = lambda x, y: (12 + x - low[0], 20 + high[1] - y)
    redraw = lambda d: re.sub(r"(-?[\d.]+(?:e-?\d+)?),(-?[\d.]+(?:e-?\d+)?)", lambda k: "{:.2f},{:.2f}".format(*put(float(k[1]), float(k[2]))), d)
    body = [text(6, 9, "Kohaku R02 分解図", 6), text(6, 15, "組立は筐体の上に、下の部品から順に重ねる。電池交換では底ぶただけを外す。", 3.6, SOFT)]
    body.append(f'<g stroke="{INK}" stroke-width=".18" stroke-linejoin="round">' + "".join(f'<path d="{redraw(d)}"/>' for d in sorted(paths)) + "</g>")
    right = 12 + high[0] - low[0]
    rise = math.cos(math.radians(tilt))
    axis = {n: (lifted[n].BoundingBox().zmin + lifted[n].BoundingBox().zmax) / 2 for n in LEVELS}
    base = put(0, 0)
    for i, (n, label) in enumerate(CALLS, 1):
        if n == "acrylic":
            reach = m.C["mechanical"]["acrylic"]["diameter"] / 2
        elif n == "holder":
            reach = 34
        else:
            reach = m.OUTER
        y = base[1] - rise * axis[n]
        if n == "feet":
            foot = m.P["hardware"]["foot"]
            front = math.radians(spin - 90)
            reach = foot["radius"] * math.cos(front) + foot["diameter"] / 2
            y -= foot["radius"] * math.sin(front) * math.sin(math.radians(tilt))
        a, b = (base[0] + reach, y), (right + 9, y)
        body += [line(a, b, 0.2, BLUE), f'<circle cx="{b[0] + 3:.2f}" cy="{y:.2f}" r="3" stroke="{BLUE}" stroke-width=".3"/>', text(b[0] + 3, y + 1.3, i, 3.6, BLUE, "middle"), text(b[0] + 8, y + 1.3, label, 4)]
    bottom = 20 + high[1] - low[1]
    for i, t in enumerate(["図にない部品: 上のねじ M3×20 6本、底ぶたのねじ M3×10 4本、M3ナット 10個、脱落防止ワッシャー 4個、スポンジ。", "数と条件は parts-list.csv、手順は project/r02/mechanics/README.md を見る。", NOTE]):
        body.append(text(6, bottom + 8 + 5.4 * i, t, 3.4, SOFT if t == NOTE else INK))
    save(out / "assembly/exploded.svg", round(right + 84), round(bottom + 24), "Kohaku R02 分解図", body)


FILLS = {"case": "#b9bec4", "lid": "#8f969e", "spacer": "#d7c08a", "bottom-art": "#4a4a50", "top-frame": "#4a4a50", "ring": "#4d9c78", "acrylic": "#cfe6f7", "j1-header": "#f0e2bf", "j1-plug": "#fff",
         "feet": "#555", "fasteners": "#e6e6e6", "leds": "#f5b73b", "holder": "#e8e8ee", "wires": "#e3a19b", "lever": "#d08a4a"}


def cut_faces(shape, plane):
    """Closed outlines of a solid on the cutting plane, in plane coordinates."""
    face = cq.Workplane(plane).rect(200, 200).extrude(0.001)
    loops = []
    for solid in shape.val().Solids():
        for f in cq.Workplane(obj=solid).intersect(face).faces(cq.selectors.ParallelDirSelector(plane.zDir)).vals():
            if abs((f.Center() - plane.origin).dot(plane.zDir)) < 1e-4:
                loops.append([ordered(w, plane) for w in [f.outerWire(), *f.innerWires()]])
    return loops


def ordered(wire, plane):
    """Points round a closed wire. Its edges come in no particular order, so join them end to end."""
    runs = []
    for e in wire.Edges():
        steps = (0, 1) if e.geomType() == "LINE" else [k / 12 for k in range(13)]
        runs.append([(q.x, q.y) for q in (plane.toLocalCoords(e.positionAt(t)) for t in steps)])
    pts = runs.pop(0)
    while runs:
        near = min(runs, key=lambda r: min(math.dist(r[0], pts[-1]), math.dist(r[-1], pts[-1])))
        runs.remove(near)
        pts += (near if math.dist(near[0], pts[-1]) <= math.dist(near[-1], pts[-1]) else near[::-1])[1:]
    return pts


def section(out, shapes):
    angle = m.J1["angleDeg"]
    a = math.radians(angle)
    plane = cq.Plane(origin=(0, 0, 0), xDir=(math.cos(a), math.sin(a), 0), normal=(math.sin(a), -math.cos(a), 0))
    k, x0, y0 = 1.9, 152, 92
    put = lambda p: (x0 + k * p[0], y0 - k * p[1])
    body = [text(6, 9, f"Kohaku R02 断面図（{angle}度と{angle + 180}度を通る面）", 6), text(6, 15, "J1と円板の受けを通る位置で切った図。単位はmm。", 3.6, SOFT)]
    for name in FILLS:
        for wires in cut_faces(shapes[name], plane):
            d = "".join("M" + "L".join("{:.2f} {:.2f}".format(*put(p)) for p in w) + "Z" for w in wires)
            body.append(f'<path d="{d}" fill="{FILLS[name]}" fill-rule="evenodd" stroke="{INK}" stroke-width=".15"/>')
    marks = [("上枠", (68, 23.4), (60, 34)), ("照明リング", (63, 21.6), (42, 34)), ("アクリル円板", (0, 19.9), (0, 34)), ("スペーサー", (-68, 18), (-64, 34)), ("底絵基板", (-40, 14.8), (-34, 34)),
             ("筐体", (-69.5, 8), (-62, -10)), ("底ぶた", (-20, 1), (-22, -10)), ("電池室（電池ケースはこの面の奥）", (0, 7), (16, -10)), ("J1とプラグ（仮形状）", (64, 13), (54, -10))]
    for label, tip, at in marks:
        body += [line(put(tip), put(at), 0.2, BLUE), text(put(at)[0], put(at)[1] + (4 if at[1] < 0 else -1.4), label, 3.6, INK, "middle")]
    levels = [(0, "0"), (m.CASE_TOP, f"{m.CASE_TOP:g}"), (m.RING_BOTTOM, f"{m.RING_BOTTOM:g}"), (m.BODY_TOP, f"{m.BODY_TOP:g}")]
    for z, label in levels:
        body += [line(put((-72, z)), put((-75, z)), 0.2, SOFT), text(put((-75.6, z))[0], put((0, z))[1] + 1, label, 3, SOFT, "end")]
    body.append(text(6, 122, NOTE, 3.4, SOFT))
    save(out / "assembly/section.svg", 304, 126, "Kohaku R02 断面図", body)


def main(out):
    for name in ("L12", "L6"):
        placement(out, name)
    shapes = m.parts()
    exploded(out, shapes)
    section(out, shapes)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE / "out")
