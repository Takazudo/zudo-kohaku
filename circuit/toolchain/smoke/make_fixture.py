"""Write a tiny KiCad project with pcbnew. It tests the tools; it is not Kohaku design data."""

import json
import re
import sys
import uuid
from pathlib import Path

import pcbnew

SHARE = Path("/usr/share/kicad")
NAME = "smoke"
VARIANT = "one-led"
MAJOR = int(pcbnew.GetMajorMinorVersion().split(".")[0])

# reference: (library, symbol, value, footprint, sheet y, net per pin, PCB x/y)
PARTS = {
    "J1": ("Connector_Generic", "Conn_01x02", "Conn", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical", 50, ("VCC", "GND"), (5, 8)),
    "R1": ("Device", "R", "33k", "Resistor_SMD:R_0603_1608Metric", 80, ("VCC", "A1"), (14, 6)),
    "R2": ("Device", "R", "33k", "Resistor_SMD:R_0603_1608Metric", 110, ("VCC", "A2"), (14, 14)),
    "D1": ("Device", "LED", "LED", "LED_SMD:LED_0603_1608Metric", 140, ("GND", "A1"), (24, 6)),
    "D2": ("Device", "LED", "LED", "LED_SMD:LED_0603_1608Metric", 170, ("GND", "A2"), (24, 14)),
}


def uid(key):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"kohaku-toolchain-smoke/{key}"))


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


def symbol(library, name):
    text = (SHARE / "symbols" / f"{library}.kicad_sym").read_text()
    body = block(text, re.search(rf'\(symbol "{re.escape(name)}"\s', text).start())
    pins = {}
    for m in re.finditer(r"\(pin ", body):
        pin = block(body, m.start())
        x, y = re.search(r"\(at (\S+) (\S+)", pin).groups()
        pins[re.search(r'\(number "([^"]+)"', pin).group(1)] = (float(x), float(y))
    return body.replace(f'(symbol "{name}"', f'(symbol "{library}:{name}"', 1), pins


def schematic(root):
    libs, items = {}, []
    for ref, (lib, name, value, fp, y, nets, _) in PARTS.items():
        libs[f"{lib}:{name}"], pins = symbol(lib, name)
        # Grid-aligned origin so that labels land exactly on pin ends.
        ox, oy = 101.6, round(y / 2.54) * 2.54
        variant = ""
        if MAJOR >= 10 and ref in ("R2", "D2"):
            variant = f'(variant (name "{VARIANT}") (dnp yes))'
        items.append(
            f'(symbol (lib_id "{lib}:{name}") (at {ox:.2f} {oy:.2f} 0) (unit 1) (exclude_from_sim no) (in_bom yes) '
            f'(on_board yes) (dnp no) (uuid "{uid(ref)}") '
            f'(property "Reference" "{ref}" (at {ox + 10:.2f} {oy:.2f} 0)) (property "Value" "{value}" (at {ox + 20:.2f} {oy:.2f} 0)) '
            f'(property "Footprint" "{fp}" (at {ox:.2f} {oy:.2f} 0) (hide yes)) '
            f'(instances (project "{NAME}" (path "/{uid("root")}" (reference "{ref}") (unit 1) {variant}))))'
        )
        for number, net in zip(("1", "2"), nets):
            px, py = pins[number]
            items.append(
                f'(global_label "{net}" (shape passive) (at {ox + px:.2f} {oy - py:.2f} 0) '
                f'(effects (font (size 1.27 1.27))) (uuid "{uid(f"{ref}.{number}")}"))'
            )
    root.joinpath(f"{NAME}.kicad_sch").write_text(
        f'(kicad_sch (version 20250114) (generator "smoke") (uuid "{uid("root")}") (paper "A4")\n'
        f'(lib_symbols {" ".join(libs.values())})\n' + "\n".join(items) + '\n(sheet_instances (path "/" (page "1"))))\n'
    )


def board(root):
    mm = lambda x, y: pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
    path = root / f"{NAME}.kicad_pcb"
    brd = pcbnew.NewBoard(str(path))
    nets = {}
    for net in ("VCC", "GND", "A1", "A2"):
        nets[net] = pcbnew.NETINFO_ITEM(brd, net)
        brd.Add(nets[net])
    if MAJOR >= 10:
        brd.AddVariant(VARIANT)
    pads = {}
    for ref, (_, _, value, fp, _, pin_nets, pos) in PARTS.items():
        lib, name = fp.split(":")
        item = pcbnew.FootprintLoad(str(SHARE / "footprints" / f"{lib}.pretty"), name)
        item.SetFPID(pcbnew.LIB_ID(lib, name))
        item.SetReference(ref)
        item.SetValue(value)
        item.SetPosition(mm(*pos))
        item.SetPath(pcbnew.KIID_PATH(f"/{uid(ref)}"))
        brd.Add(item)
        if MAJOR >= 10 and ref in ("R2", "D2"):
            item.AddVariant(VARIANT)
            variant = item.GetVariant(VARIANT)
            variant.SetDNP(True)
            item.SetVariant(variant)
        for number, net in zip(("1", "2"), pin_nets):
            pad = item.FindPadByNumber(number)
            pad.SetNet(nets[net])
            pads[ref, number] = (pad.GetPosition(), net)

    def track(net, layer, *points):
        for a, b in zip(points, points[1:]):
            t = pcbnew.PCB_TRACK(brd)
            t.SetStart(a)
            t.SetEnd(b)
            t.SetWidth(pcbnew.FromMM(0.25))
            t.SetLayer(layer)
            t.SetNet(nets[net])
            brd.Add(t)

    def via(net, at):
        v = pcbnew.PCB_VIA(brd)
        v.SetPosition(at)
        v.SetDrill(pcbnew.FromMM(0.3))
        v.SetWidth(pcbnew.FromMM(0.6))
        v.SetNet(nets[net])
        brd.Add(v)

    at = lambda ref, n: pads[ref, n][0]
    row = lambda ref, x: pcbnew.VECTOR2I(pcbnew.FromMM(x), at(ref, "1").y)
    front, back = pcbnew.F_Cu, pcbnew.B_Cu
    track("VCC", front, at("J1", "1"), mm(10, 8), row("R1", 10), at("R1", "1"))
    track("VCC", front, mm(10, 8), row("R2", 10), at("R2", "1"))
    for r, d, detour in (("R1", "D1", 3), ("R2", "D2", 11)):
        left, right = at(r, "2"), at(d, "2")
        track(f"A{r[1]}", front, left, pcbnew.VECTOR2I(left.x, pcbnew.FromMM(detour)), pcbnew.VECTOR2I(right.x, pcbnew.FromMM(detour)), right)
        drop = pcbnew.VECTOR2I(at(d, "1").x - pcbnew.FromMM(1.2), at(d, "1").y)
        track("GND", front, at(d, "1"), drop)
        via("GND", drop)
        track("GND", back, drop, pcbnew.VECTOR2I(drop.x, at("J1", "2").y))
    track("GND", back, at("J1", "2"), pcbnew.VECTOR2I(at("D1", "1").x - pcbnew.FromMM(1.2), at("J1", "2").y))

    for shape, a, b in ((pcbnew.SHAPE_T_RECT, (0, 0), (30, 20)), (pcbnew.SHAPE_T_CIRCLE, (18.5, 8), (19.5, 8))):
        edge = pcbnew.PCB_SHAPE(brd, shape)
        edge.SetStart(mm(*a))
        edge.SetEnd(mm(*b))
        edge.SetLayer(pcbnew.Edge_Cuts)
        edge.SetWidth(pcbnew.FromMM(0.1))
        brd.Add(edge)
    pcbnew.SaveBoard(str(path), brd)


def main():
    root = Path(sys.argv[1])
    root.mkdir(parents=True, exist_ok=True)
    board(root)
    schematic(root)
    pro = root / f"{NAME}.kicad_pro"
    data = json.loads(pro.read_text()) if pro.exists() else {}
    if MAJOR >= 10:
        data.setdefault("schematic", {})["variants"] = [{"name": VARIANT, "description": "R2 and D2 not fitted"}]
    pro.write_text(json.dumps(data, indent=2))


main()
