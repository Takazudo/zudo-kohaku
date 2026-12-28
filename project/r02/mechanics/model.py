"""Parametric Kohaku R02 mechanics. Run through build.py; see README.md for the frame and the assumptions."""
import copy
import json
import math
from pathlib import Path

import cadquery as cq

HERE = Path(__file__).resolve().parent
C = json.loads((HERE.parent / "contract.json").read_text(encoding="utf-8"))
P = json.loads((HERE / "params.json").read_text(encoding="utf-8"))

STACK = C["mechanical"]["stackBottomUp"]
OUTER = C["mechanical"]["outsideDiameter"] / 2
WINDOW = C["mechanical"]["windowDiameter"] / 2
LID_TOP = STACK["lid"]
CASE_TOP = LID_TOP + STACK["batteryRoom"]
ART_TOP = CASE_TOP + STACK["artBoard"]
RING_BOTTOM = ART_TOP + STACK["spacer"]
RING_TOP = RING_BOTTOM + STACK["ring"]
BODY_TOP = RING_TOP + STACK["topFrame"]
INNER_WALL = OUTER - P["case"]["wall"]
CEILING = CASE_TOP - P["case"]["ceiling"]
SCREWS = C["placement"]["screws"]
SCREW_ANGLES = [SCREWS["firstDeg"] + SCREWS["pitchDeg"] * i for i in range(SCREWS["count"])]
LEDS = C["placement"]["leds"]
LED_ANGLES = [LEDS["firstDeg"] + LEDS["pitchDeg"] * i for i in range(LEDS["count"])]
J1 = C["placement"]["j1"]
J1_PART = C["parts"]["CONN"]
OPENING = C["mechanical"]["j1Opening"]


def holder_values(params=P):
    """Drawing values, replaced one by one as soon as the real holder has been measured."""
    h, scaled, measured = C["batteryHolder"], C["batteryHolder"]["scaledFromDrawing"], params["holder"]["measured"]
    nominal = {
        "bodyLength": h["body"]["length"], "bodyWidth": h["body"]["width"], "bodyHeight": h["body"]["height"],
        "leverProtrusion": scaled["leverProtrusion"], "leverCenterFromWireSideEdge": scaled["leverCenterFromWireSideEdge"],
        "leverCenterFromLabelFace": scaled["leverCenterFromLabelFace"], "leverTravel": params["holder"]["assumedTravel"],
    }
    return {k: (measured[k] if measured.get(k) is not None else v) for k, v in nominal.items()}


H = holder_values()
HOLDER_TOP = CEILING
HOLDER_BOTTOM = HOLDER_TOP - H["bodyHeight"]
# The label face (with the cover) points down, so from above the wire side is +x.
LEVER_OFF_X = H["bodyWidth"] / 2 - H["leverCenterFromWireSideEdge"]
LEVER_ON_X = LEVER_OFF_X + H["leverTravel"]
LEVER_Z = HOLDER_BOTTOM + H["leverCenterFromLabelFace"]


def cyl(radius, z0, z1, x=0.0, y=0.0):
    return cq.Workplane("XY", origin=(x, y, z0)).circle(radius).extrude(z1 - z0)


def tube(r_in, r_out, z0, z1):
    return cq.Workplane("XY", origin=(0, 0, z0)).circle(r_out).circle(r_in).extrude(z1 - z0)


def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY", origin=((x0 + x1) / 2, (y0 + y1) / 2, z0)).rect(x1 - x0, y1 - y0).extrude(z1 - z0)


def at(radius, degrees):
    return radius * math.cos(math.radians(degrees)), radius * math.sin(math.radians(degrees))


def polar_box(r0, r1, width, degrees, z0, z1):
    """A box whose x axis is radial, turned to an angle."""
    return box(r0, r1, -width / 2, width / 2, z0, z1).rotate((0, 0, 0), (0, 0, 1), degrees)


def sector(r_in, r_out, centre, half, z0, z1):
    """An arc-shaped block."""
    a, b, m = (math.radians(centre + d) for d in (-half, half, 0))
    p = lambda r, t: (r * math.cos(t), r * math.sin(t))
    return (cq.Workplane("XY", origin=(0, 0, z0)).moveTo(*p(r_in, a)).lineTo(*p(r_out, a))
            .threePointArc(p(r_out, m), p(r_out, b)).lineTo(*p(r_in, b)).threePointArc(p(r_in, m), p(r_in, a)).close().extrude(z1 - z0))


def hexagon(across_flats, z0, z1, x=0.0, y=0.0, turn=0.0):
    w = cq.Workplane("XY", origin=(0, 0, z0)).polygon(6, across_flats / math.cos(math.pi / 6)).extrude(z1 - z0)
    return w.rotate((0, 0, 0), (0, 0, 1), turn).translate((x, y, 0))


def disc_board(z0, thickness, inner=None):
    board = cyl(OUTER, z0, z0 + thickness)
    if inner:
        board = board.cut(cyl(inner, z0 - 1, z0 + thickness + 1))
    for a in SCREW_ANGLES:
        board = board.cut(cyl(P["boards"]["screwHole"] / 2, z0 - 1, z0 + thickness + 1, *at(SCREWS["radius"], a)))
    return board


def j1_opening(z0, z1):
    half = OPENING["radial"] / 2
    return (box(OPENING["centerRadius"] - half, OPENING["centerRadius"] + half, -OPENING["tangential"] / 2, OPENING["tangential"] / 2, z0, z1)
            .edges("|Z").fillet(1.0).rotate((0, 0, 0), (0, 0, 1), OPENING["angleDeg"]))


def art_board():
    return disc_board(CASE_TOP, STACK["artBoard"]).cut(j1_opening(CASE_TOP - 1, ART_TOP + 1))


def top_frame():
    return disc_board(RING_TOP, STACK["topFrame"], WINDOW)


def acrylic():
    a = C["mechanical"]["acrylic"]
    return cyl(a["diameter"] / 2, a["bottomZ"], a["bottomZ"] + a["thickness"])


def spacer():
    s = P["spacer"]
    ledge, loc, sup, relief = s["ledge"], s["locator"], s["support"], s["j1Relief"]
    disc_radius = C["mechanical"]["acrylic"]["diameter"] / 2
    body = tube(ledge["insideRadius"], OUTER, ART_TOP, RING_BOTTOM)
    body = body.cut(tube(ledge["insideRadius"] - 1, ledge["outsideRadius"], ART_TOP + ledge["height"], RING_BOTTOM + 1))
    body = body.cut(tube(ledge["outsideRadius"], OUTER - s["wall"], ART_TOP + s["floor"], RING_BOTTOM + 1))
    # Turn the seam away from the features at 0 degrees, and inset the pads: OCC fails on coincident cylinders.
    body = body.rotate((0, 0, 0), (0, 0, 1), 20)
    for a in sup["anglesDeg"]:
        body = body.union(sector(ledge["insideRadius"] + 0.2, ledge["outsideRadius"] - 0.2, a, sup["halfAngleDeg"], ART_TOP + 0.1, ART_TOP + sup["height"]))
    top = RING_BOTTOM - loc["topBelowRing"]
    for a in loc["anglesDeg"]:
        body = body.union(sector(disc_radius + loc["clearance"], loc["outsideRadius"], a, loc["halfAngleDeg"], ART_TOP + 0.1, top))
        body = body.union(polar_box(loc["outsideRadius"] - 0.6, SCREWS["radius"], 2.4, a, ART_TOP + 0.1, top))
    for a in SCREW_ANGLES:
        x, y = at(SCREWS["radius"], a)
        body = body.union(cyl(s["bossDiameter"] / 2, ART_TOP + 0.1, RING_BOTTOM, x, y))
    for a in SCREW_ANGLES:
        x, y = at(SCREWS["radius"], a)
        body = body.cut(cyl(s["hole"] / 2, ART_TOP - 1, RING_BOTTOM + 1, x, y))
    body = body.cut(j1_opening(ART_TOP - 1, RING_BOTTOM + 1))
    return body.cut(polar_box(OPENING["centerRadius"], relief["radius"], relief["tangential"], J1["angleDeg"], relief["bottomZ"], RING_BOTTOM + 1))


def holder_pocket():
    """Inside faces of the holder's pocket: x half width, front y, rear y."""
    h = P["holder"]
    return H["bodyWidth"] / 2 + h["sideClearance"], h["switchEndY"] - H["bodyLength"], h["switchEndY"] + h["endClearance"]


def case():
    c, lid, h, w, n = P["case"], P["lid"], P["holder"], P["wire"], P["holder"]["niche"]
    shell = cyl(OUTER, LID_TOP, CASE_TOP).cut(cyl(INNER_WALL, LID_TOP - 1, CEILING))
    half, front, rear = holder_pocket()
    rail, z0 = h["railThickness"], h["railBottomZ"]
    inside = cyl(INNER_WALL + 0.5, LID_TOP, CASE_TOP)
    wire_exit = rear - 5.5
    ribs = box(-half - rail, -half, front, rear, z0, CASE_TOP)
    ribs = ribs.union(box(half, half + rail, front, wire_exit, z0, CASE_TOP))
    # Finger gaps so that the holder can be lifted by its long sides.
    ribs = ribs.cut(box(-half - rail - 1, half + rail + 1, 26, 44, z0 - 1, CEILING - 1.5))
    nx0, nx1, part = n["x"][0], n["x"][1], n["partition"]
    ribs = ribs.union(box(nx0 - part, nx1 + part, rear, rear + h["leverWall"], n["floorTopZ"] - 1.8, CASE_TOP))
    ribs = ribs.union(box(nx0 - part, nx0, rear, OUTER, n["floorTopZ"] - 1.8, CASE_TOP))
    ribs = ribs.union(box(nx1, nx1 + part, rear, OUTER, n["floorTopZ"] - 1.8, CASE_TOP))
    ribs = ribs.union(box(nx0 - part, nx1 + part, rear, OUTER, n["floorTopZ"] - 1.8, n["floorTopZ"]))
    # Wire peg with a printable flared lip, and one clip beside the holder.
    px, py = w["channelX"] + w["routeRadius"], w["pegCenterY"]
    r = w["pegDiameter"] / 2
    peg = cyl(r, w["pegBottomZ"], CASE_TOP, px, py)
    lip = cq.Workplane("XY", origin=(px, py, w["pegBottomZ"] + 1.0 + w["lip"])).circle(r).workplane(offset=-w["lip"]).circle(r + w["lip"]).loft()
    peg = peg.union(lip).union(cyl(r + w["lip"], w["pegBottomZ"], w["pegBottomZ"] + 1.0, px, py)).cut(cyl(r - 2.0, w["pegBottomZ"] - 1, CEILING, px, py))
    cx = w["channelX"]
    clip = box(cx - 1.45, cx + 3.4, w["clipY"] - 3, w["clipY"] + 3, w["pegBottomZ"], CASE_TOP).cut(box(cx - w["clipSlot"] / 2, cx + w["clipSlot"] / 2, w["clipY"] - 4, w["clipY"] + 4, w["pegBottomZ"] - 1, CEILING))
    body = shell.union(ribs.intersect(inside.union(cyl(OUTER, LID_TOP, CASE_TOP)))).union(peg).union(clip)
    for a in SCREW_ANGLES:
        x, y = at(SCREWS["radius"], a)
        body = body.union(cyl(c["mainBossDiameter"] / 2, LID_TOP + 0.3, CASE_TOP, x, y).intersect(cyl(OUTER, 0, CASE_TOP)))
    for a in lid["screwAnglesDeg"]:
        x, y = at(lid["screwRadius"], a)
        body = body.union(cyl(lid["bossDiameter"] / 2, lid["padTopZ"] + 0.1, CASE_TOP, x, y))
    for a in SCREW_ANGLES:
        x, y = at(SCREWS["radius"], a)
        body = body.cut(cyl(c["mainHole"] / 2, 0, CASE_TOP + 1, x, y))
        slot = polar_box(SCREWS["radius"] - 8, SCREWS["radius"] + 3.25, c["nutSlotWidth"], a, c["nutSeatZ"] - c["nutSlotHeight"], c["nutSeatZ"])
        body = body.cut(slot)
    for a in lid["screwAnglesDeg"]:
        x, y = at(lid["screwRadius"], a)
        body = body.cut(cyl(lid["washerRecessDiameter"] / 2, 0, lid["washerRecessTopZ"], x, y))
        body = body.cut(cyl(lid["bossHole"] / 2, 0, CASE_TOP + 1, x, y))
        body = body.cut(hexagon(lid["nutPocketAcrossFlats"], lid["nutSeatZ"], CASE_TOP + 1, x, y, a))
    # Rear switch niche and lever window.
    win = h["leverWindow"]
    body = body.cut(box(nx0, nx1, rear + h["leverWall"], OUTER + 5, n["floorTopZ"], CEILING))
    body = body.cut(box(*win["x"], rear - 1, rear + h["leverWall"] + 1, *win["z"]))
    well = P["j1Well"]
    return body.cut(polar_box(*well["radial"], well["tangential"], J1["angleDeg"], CEILING - 0.01, CASE_TOP + 1))


def lid():
    p = P["lid"]
    lip = p["lip"]
    outer = INNER_WALL - lip["clearance"]
    body = cyl(OUTER, 0, LID_TOP).union(tube(outer - lip["thickness"], outer, 0, LID_TOP + lip["height"]))
    f = p["foam"]
    body = body.union(box(-f["width"] / 2, f["width"] / 2, f["centerY"] - f["length"] / 2, f["centerY"] + f["length"] / 2, 0, LID_TOP + f["padHeight"]))
    # The holder must slide forward to free its lever, so the closing lid carries the front stop.
    q, front = p["holderStop"], P["holder"]["switchEndY"] - H["bodyLength"] - C["batteryHolder"]["body"]["tolerance"]
    y1 = front - q["gapAtLongest"]
    body = body.union(box(-q["width"] / 2, q["width"] / 2, y1 - q["thickness"], y1, 0, q["topZ"]).faces(">Z").edges(">Y").chamfer(1.0))
    # Clear the case's bosses and the rear niche.
    for a in SCREW_ANGLES:
        x, y = at(SCREWS["radius"], a)
        body = body.cut(cyl(P["case"]["mainBossDiameter"] / 2 + 0.6, LID_TOP, 10, x, y))
    n, (_, _, rear) = P["holder"]["niche"], holder_pocket()
    body = body.cut(box(n["x"][0] - 3, n["x"][1] + 3, rear - 0.6, OUTER, LID_TOP, 10))
    for a in p["screwAnglesDeg"]:
        x, y = at(p["screwRadius"], a)
        body = body.cut(cyl(p["bossDiameter"] / 2 + 0.6, p["padTopZ"], 10, x, y)).union(cyl(p["padDiameter"] / 2, 0, p["padTopZ"], x, y).intersect(cyl(outer, 0, 10)))
        body = body.cut(cyl(p["hole"] / 2, -1, 10, x, y)).cut(cyl(p["headRecessDiameter"] / 2, -1, p["headRecessDepth"], x, y))
    return body


# --- Purchased or B-owned parts: envelopes from the contract, not manufacturing data. ---

def ring_envelope():
    g = C["placement"]["ring"]
    return disc_board(g["bottomZ"], g["thickness"], g["insideDiameter"] / 2)


def leds():
    p = C["parts"]["LED"]
    face, b = LEDS["emittingFaceRadius"], p["body"]
    out = [polar_box(face, face + b["depth"], b["length"], a, RING_BOTTOM - b["height"], RING_BOTTOM) for a in LED_ANGLES]
    # Solder pads reach beyond the body on both sides.
    pads = p["padCentersLocal"]["2"][0]
    span = 2 * abs(pads) + p["padSize"][0]
    out += [polar_box(LEDS["padCenterRadius"] - p["padSize"][1] / 2, LEDS["padCenterRadius"] + p["padSize"][1] / 2, span, a, RING_BOTTOM - 0.3, RING_BOTTOM) for a in LED_ANGLES]
    return cq.Workplane(obj=cq.Compound.makeCompound([o.val() for o in out]))


def j1_header():
    b = J1_PART["body"]
    r = J1["bodyCenterRadius"]
    return polar_box(r - b["depth"] / 2, r + b["depth"] / 2, b["width"], J1["angleDeg"], RING_BOTTOM - b["height"], RING_BOTTOM)


def j1_plug():
    b, r = J1_PART["matingHousing"], J1["bodyCenterRadius"]
    return polar_box(r - b["depth"] / 2, r + b["depth"] / 2, b["width"], J1["angleDeg"], RING_BOTTOM - J1_PART["matedHeight"], RING_BOTTOM - J1_PART["body"]["height"])


def holder(grow=(0.0, 0.0, 0.0)):
    """The case only: length, width, height growth covers the drawing's tolerance. The rear end and the ceiling are the datums."""
    length, width, height = (H[k] + g for k, g in zip(("bodyLength", "bodyWidth", "bodyHeight"), grow))
    y1, r = P["holder"]["switchEndY"], width / 2
    z0 = HOLDER_TOP - height
    return box(-r, r, y1 - length + r, y1, z0, HOLDER_TOP).union(cyl(r, z0, HOLDER_TOP, 0, y1 - length + r))


def lever(x):
    s, y = C["batteryHolder"]["scaledFromDrawing"], P["holder"]["switchEndY"]
    return box(x - s["leverWidth"] / 2, x + s["leverWidth"] / 2, y, y + H["leverProtrusion"], LEVER_Z - s["leverHeight"] / 2, LEVER_Z + s["leverHeight"] / 2)


def wire_route():
    """Centre line of the pair, seen from above, as (x, y) points; and its length."""
    w = P["wire"]
    exits = C["batteryHolder"]["scaledFromDrawing"]["wireExitFromWireSideEdge"]
    x0, y0, b = H["bodyWidth"] / 2 - sum(exits) / 2, P["holder"]["switchEndY"], w["bendRadius"]
    cx, r = w["channelX"], w["routeRadius"]
    px, py = cx + r, w["pegCenterY"]
    pts = [(x0, y0 + 0.1)]
    pts += [(x0 + b - b * math.cos(t), y0 + b * math.sin(t)) for t in (math.radians(9 * i) for i in range(1, 11))]
    pts += [(cx - b + b * math.sin(t), y0 + b * math.cos(t)) for t in (math.radians(9 * i) for i in range(11))]
    jx, jy = at(J1["bodyCenterRadius"], J1["angleDeg"])
    d = math.dist((jx, jy), (px, py))
    leave = math.degrees(math.atan2(jy - py, jx - px)) - math.degrees(math.acos(r / d))
    pts += [(px + r * math.cos(math.radians(180 + (180 + leave) * i / 40)), py + r * math.sin(math.radians(180 + (180 + leave) * i / 40))) for i in range(41)]
    pts.append((jx, jy))
    return pts, sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


def wires():
    """Two stacked wires as flat-ended prisms along the route, for interference only."""
    pts, _ = wire_route()
    d, mid = P["wire"]["diameter"], (HOLDER_TOP + HOLDER_BOTTOM) / 2
    parts = []
    for a, b in zip(pts, pts[1:-1] + [pts[-1]]):
        length = math.dist(a, b)
        if length > 1e-6:
            angle = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
            parts.append(box(0, length, -d / 2, d / 2, mid - d, mid + d).rotate((0, 0, 0), (0, 0, 1), angle).translate((*a, 0)).val())
    return cq.Workplane(obj=cq.Compound.makeCompound(parts))


def screws_and_nuts():
    hw, out = P["hardware"], []
    m, n = hw["mainScrew"], hw["nut"]
    for a in SCREW_ANGLES:
        x, y = at(SCREWS["radius"], a)
        out.append(cyl(1.5, BODY_TOP - m["length"], BODY_TOP, x, y).union(cyl(m["headDiameter"] / 2, BODY_TOP, BODY_TOP + m["headHeight"], x, y)))
        out.append(hexagon(n["acrossFlats"], P["case"]["nutSeatZ"] - n["height"], P["case"]["nutSeatZ"], x, y, a).cut(cyl(1.5, 0, 20, x, y)))
    s, p = hw["lidScrew"], P["lid"]
    for a in p["screwAnglesDeg"]:
        x, y = at(p["screwRadius"], a)
        seat = p["headRecessDepth"]
        out.append(cyl(1.5, seat, seat + s["length"], x, y).union(cyl(s["headDiameter"] / 2, seat - s["headHeight"], seat, x, y)))
        out.append(hexagon(n["acrossFlats"], p["nutSeatZ"], p["nutSeatZ"] + n["height"], x, y, a).cut(cyl(1.5, 0, 20, x, y)))
    return cq.Workplane(obj=cq.Compound.makeCompound([o.val() for o in out]))


def feet():
    f = P["hardware"]["foot"]
    return cq.Workplane(obj=cq.Compound.makeCompound([cyl(f["diameter"] / 2, -f["height"], 0, *at(f["radius"], a)).val() for a in f["anglesDeg"]]))


MADE = {"case": case, "lid": lid, "spacer": spacer, "acrylic": acrylic, "bottom-art": art_board, "top-frame": top_frame}
ENVELOPES = {"ring": ring_envelope, "leds": leds, "j1-header": j1_header, "j1-plug": j1_plug, "holder": holder,
             "lever": lambda: lever(LEVER_OFF_X), "wires": wires, "fasteners": screws_and_nuts, "feet": feet}


def parts():
    return {name: make() for name, make in {**MADE, **ENVELOPES}.items()}
