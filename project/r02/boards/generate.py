"""Write the two decorative KiCad boards. Standard library only.

Usage: generate.py [output directory]. Both boards show the exposed-gold face as F.Cu, seen from above:
X = 100 + x, Y = 100 - y. This differs from the LED ring, whose F.Cu faces down.
"""
import json
import math
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "mechanics"))
import artwork

C = json.loads((HERE.parent / "contract.json").read_text(encoding="utf-8"))
P = json.loads((HERE.parent / "mechanics/params.json").read_text(encoding="utf-8"))
CENTRE = 100.0
# Copper reaches this far beyond each mask opening, so mask registration cannot expose bare laminate.
MASK_OVERLAP = 0.05
SCREWS, LEDS, OPENING = C["placement"]["screws"], C["placement"]["leds"], C["mechanical"]["j1Opening"]
OUTER, WINDOW, HOLE = C["mechanical"]["outsideDiameter"] / 2, C["mechanical"]["windowDiameter"] / 2, P["boards"]["screwHole"]
SCREW_ANGLES = [SCREWS["firstDeg"] + SCREWS["pitchDeg"] * i for i in range(SCREWS["count"])]
LED_ANGLES = [LEDS["firstDeg"] + LEDS["pitchDeg"] * i for i in range(LEDS["count"])]

LAYERS = [(0, "F.Cu", "signal", ""), (2, "B.Cu", "signal", ""), (13, "F.Paste", "user", ""), (15, "B.Paste", "user", ""),
          (5, "F.SilkS", "user", "F.Silkscreen"), (7, "B.SilkS", "user", "B.Silkscreen"), (1, "F.Mask", "user", ""), (3, "B.Mask", "user", ""),
          (17, "Dwgs.User", "user", "User.Drawings"), (19, "Cmts.User", "user", "User.Comments"), (25, "Edge.Cuts", "user", ""), (27, "Margin", "user", ""),
          (31, "F.CrtYd", "user", "F.Courtyard"), (29, "B.CrtYd", "user", "B.Courtyard"), (35, "F.Fab", "user", ""), (33, "B.Fab", "user", "")]


STACKUP = (
    '(stackup (layer "F.SilkS" (type "Top Silk Screen")) (layer "F.Paste" (type "Top Solder Paste")) (layer "F.Mask" (type "Top Solder Mask") (color "Black") (thickness 0.01)) '
    '(layer "F.Cu" (type "copper") (thickness 0.035)) (layer "dielectric 1" (type "core") (thickness 1.51) (material "FR4") (epsilon_r 4.5) (loss_tangent 0.02)) (layer "B.Cu" (type "copper") (thickness 0.035)) '
    '(layer "B.Mask" (type "Bottom Solder Mask") (color "Black") (thickness 0.01)) (layer "B.Paste" (type "Bottom Solder Paste")) (layer "B.SilkS" (type "Bottom Silk Screen")) '
    '(copper_finish "ENIG") (dielectric_constraints no))')


def num(v):
    return f"{v:.4f}".rstrip("0").rstrip(".") if abs(v) > 5e-5 else "0"


class Board:
    def __init__(self, name):
        self.name, self.items, self.count = name, [], 0

    def uid(self):
        self.count += 1
        return f'(uuid "{uuid.uuid5(uuid.NAMESPACE_URL, f"kohaku-r02/{self.name}/{self.count}")}")'

    @staticmethod
    def xy(p):
        return f"{num(CENTRE + p[0])} {num(CENTRE - p[1])}"

    def line(self, a, b, width, layer):
        self.items.append(f'(gr_line (start {self.xy(a)}) (end {self.xy(b)}) (stroke (width {num(width)}) (type solid)) (layer "{layer}") {self.uid()})')

    def circle(self, radius, width, layer):
        self.items.append(f'(gr_circle (center {self.xy((0, 0))}) (end {self.xy((radius, 0))}) (stroke (width {num(width)}) (type solid)) (fill no) (layer "{layer}") {self.uid()})')

    def arc(self, a, m, b, width, layer):
        self.items.append(f'(gr_arc (start {self.xy(a)}) (mid {self.xy(m)}) (end {self.xy(b)}) (stroke (width {num(width)}) (type solid)) (layer "{layer}") {self.uid()})')

    def polygon(self, pts, width, layer):
        body = " ".join(f"(xy {self.xy(p)})" for p in pts)
        self.items.append(f'(gr_poly (pts {body}) (stroke (width {num(width)}) (type solid)) (fill yes) (layer "{layer}") {self.uid()})')

    def text(self, value, p, size, layer):
        self.items.append(f'(gr_text "{value}" (at {self.xy(p)} 0) (layer "{layer}") {self.uid()} (effects (font (size {size} {size}) (thickness 0.15)) (justify mirror)))')

    def hole(self, ref, p):
        prop = lambda key, value, layer: f'(property "{key}" "{value}" (at 0 0 0) (layer "{layer}") (hide yes) {self.uid()} (effects (font (size 1 1) (thickness 0.15))))'
        self.items.append(f'(footprint "kohaku-mech:Hole_NPTH_3.4mm" (layer "F.Cu") {self.uid()} (at {self.xy(p)}) {prop("Reference", ref, "F.Fab")} {prop("Value", "Hole_NPTH_3.4mm", "F.Fab")} '
                          f'(attr board_only exclude_from_pos_files exclude_from_bom) (duplicate_pad_numbers_are_jumpers no) (pad "" np_thru_hole circle (at 0 0) (size {num(HOLE)} {num(HOLE)}) (drill {num(HOLE)}) (layers "*.Cu" "*.Mask") {self.uid()}))')

    def gold(self, art):
        for width, pts, closed in art.strokes:
            for a, b in zip(pts, pts[1:] + (pts[:1] if closed else [])):
                if math.dist(a, b) > 1e-6:
                    self.line(a, b, width + 2 * MASK_OVERLAP, "F.Cu")
                    self.line(a, b, width, "F.Mask")
        for pts in art.fills:
            self.polygon(pts, 2 * MASK_OVERLAP, "F.Cu")
            self.polygon(pts, 0, "F.Mask")

    def dump(self):
        layers = " ".join(f'({i} "{n}" {t}{f" {chr(34)}{u}{chr(34)}" if u else ""})' for i, n, t, u in LAYERS)
        head = [f'(kicad_pcb (version 20260206) (generator "kohaku-r02") (generator_version "10.0")', "(general (thickness 1.6) (legacy_teardrops no))", '(paper "A4")',
                f'(title_block (title "Kohaku R02 {self.name}") (rev "R02") (comment 1 "Generated by project/r02/boards/generate.py"))',
                f"(layers {layers})", f'(setup {STACKUP} (pad_to_mask_clearance 0) (allow_soldermask_bridges_in_footprints no))']
        return "\n".join([*head, *self.items, "(embedded_fonts no)", ")"]) + "\n"


def base(name):
    board = Board(name)
    board.circle(OUTER, 0.1, "Edge.Cuts")
    for i, a in enumerate(SCREW_ANGLES):
        board.hole(f"H{i + 1}", artwork.polar(SCREWS["radius"], a))
    return board


def rounded_opening(board, corner=1.0):
    a = math.radians(OPENING["angleDeg"])
    r0, t0 = OPENING["radial"] / 2, OPENING["tangential"] / 2

    def turn(radial, tangential):
        r = OPENING["centerRadius"] + radial
        return r * math.cos(a) - tangential * math.sin(a), r * math.sin(a) + tangential * math.cos(a)

    corners = [(r0, t0, 0), (-r0, t0, 90), (-r0, -t0, 180), (r0, -t0, 270)]
    arcs = []
    for r, t, start in corners:
        cr, ct = r - math.copysign(corner, r), t - math.copysign(corner, t)
        arcs.append([turn(cr + corner * math.cos(math.radians(start + d)), ct + corner * math.sin(math.radians(start + d))) for d in (0, 45, 90)])
    for i, pts in enumerate(arcs):
        board.arc(*pts, 0.1, "Edge.Cuts")
        board.line(pts[2], arcs[(i + 1) % 4][0], 0.1, "Edge.Cuts")


def bottom_art():
    board = base("bottom-art")
    rounded_opening(board)
    board.gold(artwork.water())
    board.text("KOHAKU R02 BOTTOM ART", (0, 4), 2, "B.SilkS")
    # JLCPCB prints its order number where this exact string appears.
    board.text("JLCJLCJLCJLC", (0, 0), 1.2, "B.SilkS")
    return board


def top_frame():
    board = base("top-frame")
    board.circle(WINDOW, 0.1, "Edge.Cuts")
    board.gold(artwork.frame(SCREWS["radius"], SCREW_ANGLES, LED_ANGLES, WINDOW, OUTER))
    board.text("KOHAKU R02 TOP FRAME", (0, 63.6), 1.2, "B.SilkS")
    board.text("JLCJLCJLCJLC", (0, -63.0), 1.2, "B.SilkS")
    return board


PROJECT = {
    "board": {"design_settings": {
        "rules": {"min_clearance": 0.15, "min_track_width": 0.15, "min_copper_edge_clearance": 0.3, "min_hole_clearance": 0.3, "min_hole_to_hole": 0.5,
                  "min_through_hole_diameter": 0.3, "min_text_height": 1.0, "min_text_thickness": 0.15, "min_silk_clearance": 0.0, "min_connection": 0.0},
        "rule_severities": {"footprint_type_mismatch": "error", "silk_edge_clearance": "error", "text_height": "error", "text_thickness": "error"}}},
    "meta": {"version": 3},
}


def hole_footprint():
    prop = lambda key, value, layer: f'(property "{key}" "{value}" (at 0 0 0) (layer "{layer}") (hide yes) (effects (font (size 1 1) (thickness 0.15))))'
    return (f'(footprint "Hole_NPTH_3.4mm" (version 20260206) (generator "kohaku-r02") (layer "F.Cu")\n{prop("Reference", "REF**", "F.Fab")}\n{prop("Value", "Hole_NPTH_3.4mm", "F.Fab")}\n'
            f'(attr board_only exclude_from_pos_files exclude_from_bom)\n(duplicate_pad_numbers_are_jumpers no)\n'
            f'(pad "" np_thru_hole circle (at 0 0) (size {num(HOLE)} {num(HOLE)}) (drill {num(HOLE)}) (layers "*.Cu" "*.Mask"))\n)\n')


def main(out):
    library = out / "kohaku-mech.pretty"
    library.mkdir(parents=True, exist_ok=True)
    (library / "Hole_NPTH_3.4mm.kicad_mod").write_text(hole_footprint(), encoding="utf-8")
    for board in (bottom_art(), top_frame()):
        folder = out / board.name
        folder.mkdir(exist_ok=True)
        (folder / f"{board.name}.kicad_pcb").write_text(board.dump(), encoding="utf-8")
        project = {**PROJECT, "meta": {"filename": f"{board.name}.kicad_pro", "version": 3}}
        (folder / f"{board.name}.kicad_pro").write_text(json.dumps(project, indent=2) + "\n", encoding="utf-8")
        (folder / "fp-lib-table").write_text('(fp_lib_table\n  (version 7)\n  (lib (name "kohaku-mech")(type "KiCad")(uri "${KIPRJMOD}/../kohaku-mech.pretty")(options "")(descr "Kohaku R02 mechanical footprints"))\n)\n', encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE)
