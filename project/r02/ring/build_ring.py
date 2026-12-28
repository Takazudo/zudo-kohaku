"""Write the lighting-ring KiCad projects from contract.json and ring.json.

Run inside the pinned KiCad image: circuit/toolchain/kicad.sh python3 -B project/r02/ring/build_ring.py [output folder]
"""

import json
import math
import re
import shutil
import sys
import uuid
from pathlib import Path

import pcbnew

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE / "kicad"
D = json.loads((HERE.parent / "contract.json").read_text(encoding="utf-8"))
C = json.loads((HERE / "ring.json").read_text(encoding="utf-8"))
SHARE = Path("/usr/share/kicad")
LIB = "kohaku-ring"
NAME = "kohaku-ring"
PANEL = "kohaku-ring-panel"
VARIANT = "L6"
DATE = D["date"]
XC, YC = C["sheetCenter"]
LED_N = D["placement"]["leds"]["count"]
RING = D["placement"]["ring"]
R_IN, R_OUT = RING["insideDiameter"] / 2, RING["outsideDiameter"] / 2

FOOTPRINT = {
    "LED": "LED_XL-4008WWC",
    "RES": "R_0603_1608Metric",
    "DIO": "D_SOD-323",
    "CONN": D["parts"]["CONN"]["footprint"],
    "TP": "TestPoint_Pad_D1.5mm",
}
SYMBOL = {"LED": "XL-4008WWC", "RES": "0603WAF3302T5E", "DIO": "1N4148WS", "CONN": "B2B-PH-SM4-TB", "TP": "TestPad"}
VALUE = {"LED": "XL-4008WWC", "RES": "33k 1%", "DIO": "1N4148WS", "CONN": "B2B-PH-SM4-TB(LF)(SN)"}


def uid(key):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"kohaku-r02-ring/{key}"))


def fields(kind):
    if kind == "TP":
        return {}
    part = D["parts"][kind]
    return {"Manufacturer": part["manufacturer"], "MPN": part["mpn"], "LCSC": part["lcsc"]}


# ---------------------------------------------------------------- libraries


def block(text, start):
    depth, quoted, i = 0, False, start
    while True:
        c = text[i]
        if c == "\\" and quoted:
            i += 1
        elif c == '"':
            quoted = not quoted
        elif not quoted and c in "()":
            depth += 1 if c == "(" else -1
            if depth == 0:
                return text[start : i + 1]
        i += 1


def symbols():
    """Copy the official graphics and pins under exact part names."""
    source = {
        "LED": ("Device", "LED"),
        "RES": ("Device", "R"),
        "DIO": ("Device", "D"),
        "CONN": ("Connector_Generic_MountingPin", "Conn_01x02_MountingPin"),
        "TP": ("Connector", "TestPoint"),
    }
    out = {}
    for kind, (library, old) in source.items():
        text = (SHARE / "symbols" / f"{library}.kicad_sym").read_text(encoding="utf-8")
        body = block(text, re.search(rf'\(symbol "{re.escape(old)}"\s', text).start())
        new = SYMBOL[kind]
        body = re.sub(rf'\(symbol "{re.escape(old)}((_\d+_\d+)?)"', rf'(symbol "{new}\1"', body)
        body = body.replace(f'(property "Value" "{old}"', f'(property "Value" "{new}"')
        body = body.replace('(property "Footprint" ""', f'(property "Footprint" "{LIB}:{FOOTPRINT[kind]}"')
        out[kind] = body
    (OUT / f"{LIB}.kicad_sym").write_text(
        '(kicad_symbol_lib (version 20251024) (generator "build_ring") (generator_version "10.0")\n'
        + "\n".join(out.values()) + "\n)\n", encoding="utf-8")
    return out


def led_footprint():
    led = D["parts"]["LED"]
    (px, py), (w, h) = led["padCentersLocal"]["1"], led["padSize"]
    length, depth = led["body"]["length"], led["body"]["depth"]
    front = -led["emittingFaceFromPadCenter"]
    back = front + depth
    half, window = length / 2, led["windowWidth"] / 2
    rows = [f'(footprint "{FOOTPRINT["LED"]}" (version 20260206) (generator "build_ring") (layer "F.Cu")',
            f'(descr "XINGLIGHT XL-4008WWC side view LED. Pads from the maker drawing p.7; pad 1 is the cathode (mark side), '
            f'light leaves towards -Y. Pad to body depth offset is derived from the drawing.")',
            '(tags "LED side view 4008 kohaku")']

    def text(kind, value, x, y, layer):
        rows.append(f'({kind} "{value}" (at {x} {y} 0) (layer "{layer}") (effects (font (size 1 1) (thickness 0.15))))')

    def line(layer, width, *pts):
        for a, b in zip(pts, pts[1:]):
            rows.append(f'(fp_line (start {a[0]:.3f} {a[1]:.3f}) (end {b[0]:.3f} {b[1]:.3f}) '
                        f'(stroke (width {width}) (type solid)) (layer "{layer}"))')

    text("property \"Reference\"", "REF**", 0, 2.2, "F.SilkS")
    text("property \"Value\"", FOOTPRINT["LED"], 0, 3.6, "F.Fab")
    rows.append("(attr smd) (duplicate_pad_numbers_are_jumpers no)")
    line("F.Fab", 0.1, (-half, front), (half, front), (half, back), (-half, back), (-half, front))
    line("F.Fab", 0.1, (-window, front), (0, front - 0.6), (window, front))
    text("fp_text user", "K", 1.4, -0.3, "F.Fab")
    # Silk stays behind the emitting face so nothing printed lies in front of the window.
    line("F.SilkS", 0.2, (px + w / 2 + 0.3, 0), (px + w / 2 + 0.3, back + 0.55), (0.9, back + 0.55))
    text("fp_text user", "K", px + w / 2 + 1.1, 0.35, "F.SilkS")
    cx, top, low = px + w / 2 + 0.25, front - 0.25, py + h / 2 + 0.25
    line("F.CrtYd", 0.05, (-cx, top), (cx, top), (cx, low), (-cx, low), (-cx, top))
    for number, (x, y) in led["padCentersLocal"].items():
        rows.append(f'(pad "{number}" smd rect (at {x} {y}) (size {w} {h}) (layers "F.Cu" "F.Mask" "F.Paste"))')
    rows.append(f'(model "${{KIPRJMOD}}/{LIB}.3dshapes/{FOOTPRINT["LED"]}.step" '
                '(offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))')
    return "\n".join(rows) + "\n)\n"


def hole_footprint(name, drill, descr):
    return (f'(footprint "{name}" (version 20260206) (generator "build_ring") (layer "F.Cu") (descr "{descr}")\n'
            f'(property "Reference" "REF**" (at 0 {drill / 2 + 1.2:.2f} 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))\n'
            f'(property "Value" "{name}" (at 0 {-drill / 2 - 1.2:.2f} 0) (layer "F.Fab") (hide yes) (effects (font (size 1 1) (thickness 0.15))))\n'
            '(attr board_only exclude_from_pos_files exclude_from_bom)\n'
            f'(pad "" np_thru_hole circle (at 0 0) (size {drill} {drill}) (drill {drill}) (layers "*.Cu" "*.Mask")))\n')


def footprints():
    folder = OUT / f"{LIB}.pretty"
    folder.mkdir(exist_ok=True)
    official = {"RES": "Resistor_SMD", "DIO": "Diode_SMD", "CONN": "Connector_JST", "TP": "TestPoint"}
    for kind, library in official.items():
        text = (SHARE / "footprints" / f"{library}.pretty" / f"{FOOTPRINT[kind]}.kicad_mod").read_text(encoding="utf-8")
        # JLCPCB prints silkscreen lines from 0.15 mm.
        text = text.replace("(width 0.12)", "(width 0.15)")
        if kind == "CONN":
            # The pinned image has no 3D model for this part; ours is provisional, see make_models.py.
            text = text.replace("${KICAD10_3DMODEL_DIR}/Connector_JST.3dshapes", f"${{KIPRJMOD}}/{LIB}.3dshapes")
        (folder / f"{FOOTPRINT[kind]}.kicad_mod").write_text(text, encoding="utf-8")
    (folder / f"{FOOTPRINT['LED']}.kicad_mod").write_text(led_footprint(), encoding="utf-8")
    panel = C["panel"]
    for name, drill, descr in (
        ("ScrewHole", D["placement"]["screws"]["hole"], "M3 clearance hole, no copper"),
        ("ToolingHole", D["assembly"]["requirements"]["toolingHole"], "Assembly tooling hole on the breakaway frame"),
        ("MouseBite", panel["mouseBites"]["drill"], "One perforation of a breakaway tab"),
    ):
        (folder / f"{name}.kicad_mod").write_text(hole_footprint(name, drill, descr), encoding="utf-8")
    fid = "Fiducial_1mm_Mask2mm"
    text = (SHARE / "footprints/Fiducial.pretty" / f"{fid}.kicad_mod").read_text(encoding="utf-8")
    (folder / f"{fid}.kicad_mod").write_text(text, encoding="utf-8")
    for table, kind, suffix in (("fp-lib-table", "fp_lib_table", "pretty"), ("sym-lib-table", "sym_lib_table", "kicad_sym")):
        (OUT / table).write_text(
            f'({kind}\n  (version 7)\n  (lib (name "{LIB}")(type "KiCad")(uri "${{KIPRJMOD}}/{LIB}.{suffix}")(options "")(descr "Kohaku R02 lighting ring"))\n)\n')


# ---------------------------------------------------------------- schematic

G = 1.27


def schematic(library):
    """Draw one readable sheet: J1 and D13 on the left, then twelve identical branches between two rails."""
    items, joints, seen = [], [], []

    def add(kind, ref, x, y, angle=0, mirror="", label=(3, -1.5), value=None, justify="left"):
        value = value or VALUE[kind]
        props = {"Reference": ref, "Value": value, "Footprint": f"{LIB}:{FOOTPRINT[kind]}", "Datasheet": "", "Description": ""}
        props.update(fields(kind))
        rows = []
        for i, (key, text) in enumerate(props.items()):
            hide = "" if i < 2 else " (hide yes)"
            rows.append(f'(property "{key}" "{text}" (at {x + label[0]:.2f} {y + label[1] + 2.2 * min(i, 1):.2f} {angle % 180}){hide} '
                        f'(effects (font (size 1.27 1.27)) (justify {justify})))')
        dnp = f'(variant (name "{VARIANT}") (dnp yes))' if ref in D["variants"]["L6"]["dnp"] else ""
        bom = "no" if kind == "TP" else "yes"
        items.append(
            f'(symbol (lib_id "{LIB}:{SYMBOL[kind]}") (at {x:.2f} {y:.2f} {angle}) {mirror} (unit 1) (exclude_from_sim no) '
            f'(in_bom {bom}) (on_board yes) (in_pos_files {bom}) (dnp no) (uuid "{uid(ref)}")\n' + "\n".join(rows)
            + f'\n(instances (project "{NAME}" (path "/{uid("root")}" (reference "{ref}") (unit 1) {dnp}))))')
        seen.append(ref)

    def wire(*pts):
        for a, b in zip(pts, pts[1:]):
            items.append(f'(wire (pts (xy {a[0]:.2f} {a[1]:.2f}) (xy {b[0]:.2f} {b[1]:.2f})) '
                         f'(stroke (width 0) (type default)) (uuid "{uid(("wire", a, b))}"))')

    def label(net, x, y, angle=0):
        items.append(f'(global_label "{net}" (shape passive) (at {x:.2f} {y:.2f} {angle}) (fields_autoplaced yes) '
                     f'(effects (font (size 1.27 1.27)) (justify {"right" if angle == 180 else "left"})) (uuid "{uid(("label", net, x, y))}"))')

    def note(text, x, y, size=2):
        items.append(f'(text "{text}" (exclude_from_sim no) (at {x:.2f} {y:.2f} 0) '
                     f'(effects (font (size {size} {size})) (justify left)) (uuid "{uid(("note", x, y))}"))')

    top, bottom = 80 * G, 104 * G
    x0 = 28 * G
    add("CONN", "J1", x0, top, mirror="(mirror y)", label=(-6, -7), justify="right")
    items.append(f'(no_connect (at {x0:.2f} {top + 6 * G:.2f}) (uuid "{uid("nc")}"))')
    pin1, pin2 = (x0 + 4 * G, top), (x0 + 4 * G, top + 2 * G)
    tp1, d13 = (x0 + 12 * G, top), x0 + 22 * G
    add("DIO", "D13", d13, top, angle=180, label=(-3, -6), justify="right")
    wire(pin1, tp1, (d13 - 3 * G, top))
    joints.append(tp1)
    add("TP", "TP1", *tp1, value="BAT+")
    label("BAT+", x0 + 8 * G, top + 4 * G)
    wire((x0 + 8 * G, top), (x0 + 8 * G, top + 4 * G))
    xs = [d13 + (16 + 18 * i) * G for i in range(LED_N)]
    tp2 = (d13 + 8 * G, top)
    add("TP", "TP2", *tp2, value="VLED")
    joints.append(tp2)
    joints.append((x0 + 8 * G, top))
    wire((d13 + 3 * G, top), tp2, *[(x, top) for x in xs])
    label("VLED", xs[-1] + 2 * G, top)
    wire((xs[-1], top), (xs[-1] + 2 * G, top))
    tp3 = (d13 + 8 * G, bottom)
    gx = pin2[0] + 2 * G
    wire(pin2, (gx, pin2[1]), (gx, bottom), tp3, *[(x, bottom) for x in xs])
    add("TP", "TP3", *tp3, value="GND")
    joints.append(tp3)
    label("GND", xs[-1] + 2 * G, bottom)
    wire((xs[-1], bottom), (xs[-1] + 2 * G, bottom))
    for n, x in enumerate(xs, 1):
        r, led = top + 5 * G, top + 16 * G
        add("RES", f"R{n}", x, r, label=(2.2, -1))
        add("LED", f"D{n}", x, led, angle=90, label=(4.2, 0), justify="right")
        wire((x, top), (x, r - 3 * G))
        mid = (x, top + 10 * G)
        wire((x, r + 3 * G), mid, (x, led - 3 * G))
        label(f"LED{n}_A", x + 2 * G, mid[1])
        wire(mid, (x + 2 * G, mid[1]))
        wire((x, led + 3 * G), (x, bottom))
        joints += [(x, top), mid, (x, bottom)]
    for p in joints:
        items.append(f'(junction (at {p[0]:.2f} {p[1]:.2f}) (diameter 0) (color 0 0 0 0) (uuid "{uid(("joint", p))}"))')
    note("Kohaku R02 lighting ring", x0, 40 * G, 4)
    note("Default = L12 (12 LEDs). Variant L6: even D and R of D1-D12 / R1-R12 are DNP. Same bare board.", x0, 46 * G)
    note("J1 pin 1 = red wire = BAT+, pin 2 = black wire = GND. Confirm on the real holder before ordering (O1).", x0, 50 * G)
    note("LED pin 1 = cathode (mark side), pin 2 = anode. EasyEDA numbers this part the other way round.", x0, 54 * G)
    note("The battery holder with switch (BT1) and 2 x CR2032 are bought separately and plug into J1.", x0, 58 * G)
    libs = "\n".join(body.replace(f'(symbol "{SYMBOL[k]}"', f'(symbol "{LIB}:{SYMBOL[k]}"', 1) for k, body in library.items())
    (OUT / f"{NAME}.kicad_sch").write_text(
        f'(kicad_sch (version 20260306) (generator "eeschema") (generator_version "10.0") (uuid "{uid("root")}") (paper "A3")\n'
        f'(title_block (title "Kohaku R02 lighting ring") (date "{DATE}") (rev "R02") '
        '(comment 1 "Prototype design data. Physical tests: NOT RUN."))\n'
        f'(lib_symbols\n{libs}\n)\n' + "\n".join(items) + '\n(sheet_instances (path "/" (page "1")))\n(embedded_fonts no))\n', encoding="utf-8")
    return seen


# ---------------------------------------------------------------- board

mm = pcbnew.FromMM


def P(radius, theta):
    a = math.radians(theta)
    return pcbnew.VECTOR2I(mm(XC - radius * math.cos(a)), mm(YC - radius * math.sin(a)))


def local(theta, radius, x, y):
    """Radius and angle of a point given in the frame of a part placed at theta (x towards smaller angles, y outwards)."""
    r, t = math.hypot(radius + y, x), math.degrees(math.atan2(-x, radius + y))
    return r, theta + t


class Board:
    def __init__(self, path):
        self.path, self.b = path, pcbnew.NewBoard(str(path))
        # A fixed seed keeps item identifiers, and so the saved file, the same on every run.
        pcbnew.KIID.SeedGenerator(20261228)
        self.nets = {}
        self.b.AddVariant(VARIANT)

    def net(self, name):
        if name not in self.nets:
            self.nets[name] = pcbnew.NETINFO_ITEM(self.b, name)
            self.b.Add(self.nets[name])
        return self.nets[name]

    def place(self, name, ref, at, angle=0, value=None):
        f = pcbnew.FootprintLoad(str(OUT / f"{LIB}.pretty"), name)
        f.SetFPID(pcbnew.LIB_ID(LIB, name))
        f.SetReference(ref)
        f.SetValue(value or name)
        f.SetPosition(at)
        f.SetOrientationDegrees(angle)
        self.b.Add(f)
        return f

    def part(self, kind, ref, radius, theta, nets, turn=0, value=None):
        f = self.place(FOOTPRINT[kind], ref, P(radius, theta), (270 - theta + turn) % 360, value or VALUE[kind])
        f.SetPath(pcbnew.KIID_PATH(f"/{uid(ref)}"))
        f.SetSheetname("/")
        f.SetSheetfile(f"{NAME}.kicad_sch")
        for key, text in fields(kind).items():
            f.SetField(key, text)
            f.GetField(key).SetVisible(False)
            f.GetField(key).SetLayer(pcbnew.F_Fab)
        if kind == "TP":
            f.SetExcludedFromBOM(True)
            f.SetExcludedFromPosFiles(True)
        if ref in D["variants"]["L6"]["dnp"]:
            f.AddVariant(VARIANT)
            v = f.GetVariant(VARIANT)
            v.SetDNP(True)
            f.SetVariant(v)
        for pad in f.Pads():
            pad.SetNet(self.net(nets[pad.GetNumber()]))
        return f

    def track(self, net, width, *points, layer=pcbnew.F_Cu):
        for a, b in zip(points, points[1:]):
            t = pcbnew.PCB_TRACK(self.b)
            t.SetStart(a)
            t.SetEnd(b)
            t.SetWidth(mm(width))
            t.SetLayer(layer)
            t.SetNet(self.net(net))
            self.b.Add(t)

    def arc_track(self, net, width, radius, a, b):
        t = pcbnew.PCB_ARC(self.b)
        t.SetStart(P(radius, a))
        t.SetMid(P(radius, (a + b) / 2))
        t.SetEnd(P(radius, b))
        t.SetWidth(mm(width))
        t.SetLayer(pcbnew.F_Cu)
        t.SetNet(self.net(net))
        self.b.Add(t)

    def via(self, net, at):
        v = pcbnew.PCB_VIA(self.b)
        v.SetPosition(at)
        v.SetDrill(mm(C["copper"]["viaDrill"]))
        v.SetWidth(mm(C["copper"]["viaDiameter"]))
        v.SetNet(self.net(net))
        self.b.Add(v)

    def edge(self, shape, *points):
        s = pcbnew.PCB_SHAPE(self.b, shape)
        if shape == pcbnew.SHAPE_T_ARC:
            s.SetArcGeometry(*points)
        else:
            s.SetStart(points[0])
            s.SetEnd(points[1])
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.1))
        self.b.Add(s)

    def text(self, value, at, size=1.0, angle=0, layer=pcbnew.F_SilkS):
        t = pcbnew.PCB_TEXT(self.b)
        t.SetText(value)
        t.SetPosition(at)
        t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
        t.SetTextThickness(mm(0.15 * max(1, size)))
        t.SetTextAngleDegrees(angle)
        t.SetLayer(layer)
        self.b.Add(t)

    def area(self, outlines, layers, net=None):
        z = pcbnew.ZONE(self.b)
        # SetOutline() would hand the zone an object that Python later frees.
        poly = z.Outline()
        for i, points in enumerate(outlines):
            chain = pcbnew.SHAPE_LINE_CHAIN()
            for p in points:
                chain.Append(p)
            chain.SetClosed(True)
            poly.AddOutline(chain) if i == 0 else poly.AddHole(chain)
        mask = pcbnew.LSET()
        for layer in layers:
            mask.AddLayer(layer)
        z.SetLayerSet(mask)
        if net is None:
            z.SetIsRuleArea(True)
            z.SetDoNotAllowTracks(True)
            z.SetDoNotAllowVias(True)
            z.SetDoNotAllowZoneFills(True)
            z.SetDoNotAllowPads(False)
            z.SetDoNotAllowFootprints(False)
        else:
            z.SetNet(self.net(net))
            z.SetLocalClearance(mm(0.25))
            z.SetMinThickness(mm(0.25))
            z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
            z.SetThermalReliefGap(mm(0.3))
            z.SetThermalReliefSpokeWidth(mm(0.4))
            z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        self.b.Add(z)

    def finish(self):
        # The filler crashes on a board that was never loaded from disk.
        pcbnew.SaveBoard(str(self.path), self.b)
        project(self.path.stem)
        loaded = pcbnew.LoadBoard(str(self.path))
        pcbnew.ZONE_FILLER(loaded).Fill(loaded.Zones())
        pcbnew.SaveBoard(str(self.path), loaded)


def circle(radius, center=None, steps=720):
    cx, cy = center or (XC, YC)
    return [pcbnew.VECTOR2I(mm(cx + radius * math.cos(2 * math.pi * i / steps)), mm(cy + radius * math.sin(2 * math.pi * i / steps)))
            for i in range(steps)]


def vled_path(board):
    """Follow the resistors from D13 round to R1, stepping outwards past each screw. The path does not cross J1."""
    v, screws = C["vled"], D["placement"]["screws"]
    low, high = v["radius"], v["radiusAtScrew"]
    leds = D["placement"]["leds"]
    taps = {}
    for n in range(1, LED_N + 1):
        theta = leds["firstDeg"] + (n - 1) * leds["pitchDeg"]
        theta += 360 if theta < C["d13"]["angleDeg"] else 0
        taps[f"R{n}"] = local(theta, C["resistor"]["radius"], 0.825, 0)
    tp2 = C["testPads"]["TP2"]
    taps["TP2"] = (tp2["radius"], tp2["angleDeg"])
    start = local(C["d13"]["angleDeg"], C["d13"]["radius"], -1.05, 0)[1]
    end = max(t for _, t in taps.values())
    path = [(start, low)]
    for k in range(-1, 2 * screws["count"]):
        s = screws["firstDeg"] + k * screws["pitchDeg"]
        if start < s - v["transitionHalfDeg"] and s + v["transitionHalfDeg"] < end:
            path += [(s - v["transitionHalfDeg"], low), (s - v["screwHalfDeg"], high),
                     (s + v["screwHalfDeg"], high), (s + v["transitionHalfDeg"], low)]
    path += [(t, low) for _, t in taps.values()]
    path.sort()
    for (a, ra), (b, rb) in zip(path, path[1:]):
        if ra == rb:
            board.arc_track("VLED", v["width"], ra, a, b)
        else:
            board.track("VLED", v["width"], P(ra, a), P(rb, b))
    for r, t in taps.values():
        board.track("VLED", C["copper"]["signalWidth"], P(r, t), P(low, t))


def ring(board):
    """Copper, parts and silkscreen of the ring itself; the outline is added by the caller."""
    at, leds = D["placement"], D["placement"]["leds"]
    w = C["copper"]["signalWidth"]
    for n in range(1, LED_N + 1):
        theta, rp = leds["firstDeg"] + (n - 1) * leds["pitchDeg"], leds["padCenterRadius"]
        q = lambda x, y: P(*local(theta, rp, x, y))
        board.part("LED", f"D{n}", rp, theta, {"1": "GND", "2": f"LED{n}_A"})
        # Turned by 180 degrees so that pad 2 faces the LED anode.
        r = board.part("RES", f"R{n}", C["resistor"]["radius"], theta, {"1": "VLED", "2": f"LED{n}_A"}, turn=180)
        r.Reference().SetPosition(q(0, C["resistor"]["radius"] - rp + 1.5))
        dy = C["resistor"]["radius"] - rp
        board.track(f"LED{n}_A", w, q(-1.85, 0), q(-1.85, dy - 1.025), q(-0.825, dy))
        board.track("GND", w, q(1.85, 0), q(2.3, 1.6))
        board.via("GND", q(2.3, 1.6))
    j1, d13 = at["j1"], C["d13"]
    j = lambda x, y: local(j1["angleDeg"], j1["footprintOriginRadius"], x, y)
    f = board.part("CONN", "J1", j1["footprintOriginRadius"], j1["angleDeg"],
                   {"1": "BAT+", "2": "GND", "MP": "unconnected-(J1-MountPin-PadMP)"})
    f.Reference().SetPosition(P(*j(0, -5.6)))
    board.text("1+", P(*j(-3.0, 2.95)), angle=270 - j1["angleDeg"] - 180)
    board.text("2-", P(*j(3.0, 2.95)), angle=270 - j1["angleDeg"] - 180)
    board.track("GND", 0.5, P(*j(1, 1.6)), P(*j(2.5, 1.6)))
    board.via("GND", P(*j(2.5, 1.6)))
    # The two fixing tabs share one unused copper island; it touches no net.
    board.track("unconnected-(J1-MountPin-PadMP)", w, P(*j(-3.4, -2.9)), P(*j(3.4, -2.9)))
    d = board.part("DIO", "D13", d13["radius"], d13["angleDeg"], {"1": "VLED", "2": "BAT+"})
    d.Reference().SetPosition(P(*local(d13["angleDeg"], d13["radius"], -3.6, 0)))
    anode, cathode = (local(d13["angleDeg"], d13["radius"], x, 0) for x in (1.05, -1.05))
    pin = math.degrees(math.asin(1 / d13["radius"])) + j1["angleDeg"]
    tp1 = C["testPads"]["TP1"]
    board.arc_track("BAT+", 0.5, d13["radius"], pin, tp1["angleDeg"])
    board.arc_track("BAT+", 0.5, d13["radius"], tp1["angleDeg"], anode[1])
    board.track("BAT+", w, P(d13["radius"], tp1["angleDeg"]), P(tp1["radius"], tp1["angleDeg"]))
    vled_path(board)
    for ref, t in C["testPads"].items():
        f = board.part("TP", ref, t["radius"], t["angleDeg"], {"1": t["net"]}, value=t["net"])
        f.Reference().SetVisible(False)
        board.text(t["net"], P(t["radius"] - 1.75, t["angleDeg"]), angle=(90 - t["angleDeg"]))
    s = at["screws"]
    for k in range(s["count"]):
        theta = s["firstDeg"] + k * s["pitchDeg"]
        c = P(s["radius"], theta)
        board.place("ScrewHole", f"H{k + 1}", c)
        board.area([circle(C["screwCopperKeepoutRadius"], (c.x / 1e6, c.y / 1e6), 72)], (pcbnew.F_Cu, pcbnew.B_Cu))
    keep, tabs = C["panel"]["tabCopperKeepout"], C["panel"]["tabs"]
    for k in range(tabs["count"]):
        theta = tabs["firstDeg"] + k * tabs["pitchDeg"]
        half = math.degrees(keep["width"] / 2 / R_OUT)
        steps = [theta - half + half * i / 4 for i in range(9)]
        board.area([[P(keep["radius"], t) for t in steps] + [P(R_OUT, t) for t in reversed(steps)]], (pcbnew.F_Cu, pcbnew.B_Cu))
    copper = C["copper"]
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        board.area([circle(copper["gndOuterRadius"]), circle(copper["gndInnerRadius"])], (layer,), "GND")
    board.text("KOHAKU R02 RING", P(65.6, 90))
    board.text(f"{DATE}  THIS SIDE DOWN", P(63.6, 90))
    board.text("[ ] L12   [ ] L6", P(64.6, 270))
    board.edge(pcbnew.SHAPE_T_CIRCLE, P(0, 0), P(R_IN, 0))


def panel_frame(board):
    p, tabs, bites = C["panel"], C["panel"]["tabs"], C["panel"]["mouseBites"]
    x0, y0 = XC - p["size"][0] / 2, YC - p["size"][1] / 2
    at = lambda q: pcbnew.VECTOR2I(mm(x0 + q[0]), mm(y0 + q[1]))
    board.edge(pcbnew.SHAPE_T_RECT, at((0, 0)), at(p["size"]))
    mid, half = R_OUT + p["slotWidth"] / 2, p["slotWidth"] / 2
    # Slot ends are half circles of the cutter, so the neck is measured at mid slot.
    end = math.degrees((tabs["neck"] / 2 + half) / mid)
    for k in range(tabs["count"]):
        theta = tabs["firstDeg"] + k * tabs["pitchDeg"]
        a, b = theta + end, theta + tabs["pitchDeg"] - end
        for r in (R_OUT, R_OUT + p["slotWidth"]):
            board.edge(pcbnew.SHAPE_T_ARC, P(r, a), P(r, (a + b) / 2), P(r, b))
        for t, sign in ((a, -1), (b, 1)):
            board.edge(pcbnew.SHAPE_T_ARC, P(R_OUT, t), P(*local(t, mid, -sign * half, 0)), P(R_OUT + p["slotWidth"], t))
        for i in range(bites["count"]):
            shift = (i - (bites["count"] - 1) / 2) * bites["pitch"]
            board.place("MouseBite", f"MB{k + 1}.{i + 1}", P(bites["radius"], theta + math.degrees(shift / bites["radius"])))
    for i, q in enumerate(p["fiducials"], 1):
        f = board.place("Fiducial_1mm_Mask2mm", f"FID{i}", at(q))
        f.SetBoardOnly(True)
        f.SetExcludedFromBOM(True)
        f.SetExcludedFromPosFiles(True)
        f.Reference().SetVisible(False)
    for i, q in enumerate(p["toolingHoles"], 1):
        board.place("ToolingHole", f"TH{i}", at(q))
    # JLCPCB prints its order number over this mark, which keeps it off the ring.
    board.text("JLCJLCJLCJLC", at((80, 3)), 1.2)
    board.text("KOHAKU R02 RING PANEL - BREAK OFF FRAME", at((80, 157.2)), 1.2)
    board.b.GetDesignSettings().SetAuxOrigin(at((0, p["size"][1])))


RULES = {
    "min_clearance": 0.2, "min_track_width": 0.25, "min_copper_edge_clearance": 0.4, "min_hole_clearance": 0.25,
    "min_hole_to_hole": 0.3, "min_via_diameter": 0.6, "min_via_annular_width": 0.15, "min_through_hole_diameter": 0.3,
    "min_silk_clearance": 0.15, "min_text_height": 1.0, "min_text_thickness": 0.15, "solder_mask_to_copper_clearance": 0.0,
}


def project(name):
    data = {
        "meta": {"filename": f"{name}.kicad_pro", "version": 3},
        "board": {"design_settings": {"rules": RULES, "defaults": {"silk_line_width": 0.15}}},
        "net_settings": {"classes": [{"name": "Default", "clearance": 0.2, "track_width": 0.3, "via_diameter": 0.6, "via_drill": 0.3}]},
        "schematic": {"variants": [{"name": VARIANT, "description": "6 LEDs: D2, D4 ... D12 and R2, R4 ... R12 not fitted"}]},
    }
    (OUT / f"{name}.kicad_pro").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    models = OUT / f"{LIB}.3dshapes"
    if not models.exists():
        shutil.copytree(HERE / "kicad" / f"{LIB}.3dshapes", models)
    library = symbols()
    footprints()
    schematic(library)
    for name, outline in ((NAME, None), (PANEL, panel_frame)):
        # Start from no files: leftovers change how many identifiers KiCad draws before the first item.
        for suffix in ("kicad_pcb", "kicad_pro", "kicad_prl"):
            (OUT / f"{name}.{suffix}").unlink(missing_ok=True)
        board = Board(OUT / f"{name}.kicad_pcb")
        ring(board)
        if outline:
            outline(board)
        else:
            board.edge(pcbnew.SHAPE_T_CIRCLE, P(0, 0), P(R_OUT, 0))
            board.b.GetDesignSettings().SetAuxOrigin(P(0, 0))
        board.finish()
        project(name)


main()
