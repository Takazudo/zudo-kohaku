"""Mesh the mechanical model for the site's 3D previews: the whole lamp without the ring, and a cut through one LED.

Run through build.sh. Usage: assembly_view.py <output directory>
The ring and its parts come from ring.glb; both files share the contract's origin.
"""

import math
import sys
from pathlib import Path

import cadquery as cq
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "mechanics")]
import artwork
import glb
import model as m

# Linear RGB, alpha, metal, roughness. Colours only tell the parts apart; the printed parts are black in the design.
MATERIALS = {
    "print": (0.30, 0.30, 0.33, 1, 0, 0.8), "lid": (0.22, 0.22, 0.24, 1, 0, 0.8), "spacer": (0.28, 0.28, 0.31, 1, 0, 0.8),
    "board": (0.008, 0.010, 0.012, 1, 0, 0.45), "gold": (0.75, 0.47, 0.13, 1, 0.9, 0.35),
    "acrylic": (0.72, 0.86, 0.95, 0.28, 0, 0.08), "engraving": (0.95, 0.95, 0.95, 1, 0, 0.9),
    "holder": (0.22, 0.42, 0.75, 1, 0, 0.6), "lever": (0.6, 0.18, 0.03, 1, 0, 0.6), "wire": (0.45, 0.04, 0.03, 1, 0, 0.6),
    "plug": (0.85, 0.85, 0.82, 1, 0, 0.6), "metal": (0.55, 0.55, 0.56, 1, 0.9, 0.35), "foot": (0.12, 0.12, 0.12, 1, 0, 0.95),
    "ring": (0.03, 0.12, 0.08, 1, 0, 0.5), "led": (0.80, 0.80, 0.74, 1, 0, 0.5), "window": (1.0, 0.64, 0.10, 1, 0, 0.35),
}
TOLERANCE, ANGLE = 0.04, 0.25
SKIN = 0.02  # lift flat artwork off its face so that it stays visible


def y_up(points):
    """Contract frame (x right, y rear, z up) to glTF (x right, y up, z front)."""
    points = np.asarray(points, float)
    return np.stack([points[..., 0], points[..., 2], -points[..., 1]], axis=-1)


def mesh(shape):
    vertices, faces = shape.val().tessellate(TOLERANCE, ANGLE)
    return y_up(np.array([v.toTuple() for v in vertices])[np.array(faces)])


def flat(art, z):
    out = []
    for width, points, closed in art.strokes:
        for a, b in zip(points, points[1:] + (points[:1] if closed else [])):
            length = math.dist(a, b)
            if length < 1e-6:
                continue
            # A quarter width past each end closes the outer corner between segments.
            ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
            h, e = width / 2, width / 4
            corner = lambda p, k, s: (p[0] + ux * e * k - uy * h * s, p[1] + uy * e * k + ux * h * s, z)
            p, q, r, s = corner(a, -1, -1), corner(b, 1, -1), corner(b, 1, 1), corner(a, -1, 1)
            out += [(p, q, r), (p, r, s)]
    parts = [y_up(np.array(out))]
    for points in art.fills:
        face = cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(x, y, z) for x, y in points], close=True))
        vertices, faces = face.tessellate(0.05)
        parts.append(y_up(np.array([v.toTuple() for v in vertices])[np.array(faces)]))
    return np.concatenate(parts)


def lamp(path):
    shapes = m.parts()
    acrylic_bottom = m.C["mechanical"]["acrylic"]["bottomZ"]
    parts = [(f"{name}~body", material, mesh(shapes[name])) for name, material in (
        ("case", "print"), ("lid", "lid"), ("spacer", "spacer"), ("bottom-art", "board"), ("top-frame", "board"), ("acrylic", "acrylic"),
        ("holder", "holder"), ("wires", "wire"), ("j1-plug", "plug"), ("feet", "foot"))]
    parts += [("holder~lever", "lever", mesh(shapes["lever"])),
              ("bottom-art~gold", "gold", flat(artwork.water(), m.ART_TOP + SKIN)),
              ("top-frame~gold", "gold", flat(artwork.frame(m.SCREWS["radius"], m.SCREW_ANGLES, m.LED_ANGLES, m.WINDOW, m.OUTER), m.BODY_TOP + SKIN)),
              ("acrylic~engraving", "engraving", flat(artwork.koi_pair(), acrylic_bottom - SKIN))]
    groups = {"main-screws": [], "main-nuts": [], "lid-screws": [], "lid-nuts": []}
    for solid in shapes["fasteners"].val().Solids():
        c, b = solid.Center(), solid.BoundingBox()
        owner = "main" if abs(math.hypot(c.x, c.y) - m.SCREWS["radius"]) < 0.3 else "lid"
        groups[f"{owner}-{'screws' if b.zlen > 5 else 'nuts'}"].append(mesh(cq.Workplane(obj=solid)))
    want = {"main-screws": 6, "main-nuts": 6, "lid-screws": 4, "lid-nuts": 4}
    if {k: len(v) for k, v in groups.items()} != want:
        sys.exit(f"unexpected fasteners: { {k: len(v) for k, v in groups.items()} }")
    parts += [(f"{name}~body", "metal", np.concatenate(found)) for name, found in groups.items()]
    glb.write(path, parts, MATERIALS)
    report(path, parts)


def light_path(path):
    """A slice from the optical axis of D1 backwards, turned so that D1 points along +x."""
    part, first = m.C["parts"]["LED"], m.LED_ANGLES[0]
    face, (low, high) = m.LEDS["emittingFaceRadius"], part["windowHeightFromBoard"]
    slab = m.box(51, 66, 0, 5, m.CASE_TOP - 1, m.BODY_TOP + 1)
    window = m.polar_box(face, face + 0.3, part["windowWidth"], first, m.RING_BOTTOM - high, m.RING_BOTTOM - low)
    shapes = {"case": (m.case(), "print"), "bottom-art": (m.art_board(), "board"), "spacer": (m.spacer(), "spacer"), "acrylic": (m.acrylic(), "acrylic"),
              "ring": (m.ring_envelope(), "ring"), "led": (m.leds().cut(window), "led"), "window": (window, "window"), "top-frame": (m.top_frame(), "board")}
    parts = [(f"{name}~body", material, mesh(shape.rotate((0, 0, 0), (0, 0, 1), -first).intersect(slab))) for name, (shape, material) in shapes.items()]
    glb.write(path, parts, MATERIALS)
    report(path, parts)


def report(path, parts):
    print(f"{path.name}: {len(parts)} pieces, {sum(len(p[2]) for p in parts)} triangles, {path.stat().st_size} bytes")


out = Path(sys.argv[1])
lamp(out / "lamp.glb")
light_path(out / "light-path.glb")
