"""Turn KiCad's GLB export of the ring into the site's preview: assembled pose, named parts, small file.

Run through build.sh. Usage: ring_view.py <KiCad export> <output>
"""

import json
import re
import sys
from pathlib import Path

import numpy as np

import glb

HERE = Path(__file__).resolve().parent
CONTRACT = json.loads((HERE.parent / "contract.json").read_text(encoding="utf-8"))
XC, YC = json.loads((HERE.parent / "ring/ring.json").read_text(encoding="utf-8"))["sheetCenter"]
RING_BOTTOM = CONTRACT["placement"]["ring"]["bottomZ"]

# Linear RGB, alpha, metal, roughness. Colours only tell the parts apart; mask colour is not decided yet.
MATERIALS = {
    "led": (0.80, 0.80, 0.74, 1, 0, 0.5), "window": (1.0, 0.64, 0.10, 1, 0, 0.35), "mark": (0.01, 0.21, 0.03, 1, 0, 0.6),
    "resistor": (0.02, 0.02, 0.025, 1, 0, 0.5), "terminal": (0.62, 0.62, 0.62, 1, 0.8, 0.35),
    "diode": (0.02, 0.02, 0.02, 1, 0, 0.5), "marking": (0.75, 0.75, 0.70, 1, 0, 0.6), "connector": (0.79, 0.73, 0.57, 1, 0, 0.6),
    "fr4": (0.42, 0.45, 0.29, 1, 0, 0.8), "copper": (0.70, 0.40, 0.14, 1, 0.9, 0.4), "pads": (0.70, 0.62, 0.40, 1, 0.8, 0.4),
    "mask": (0.03, 0.12, 0.08, 0.83, 0, 0.5), "silk": (0.9, 0.9, 0.9, 1, 0, 0.9),
}
CAD_COLOR = {  # sRGB-ish keys as KiCad writes them, rounded
    (0.42, 0.45, 0.29): "fr4", (0.70, 0.61, 0.0): "copper", (0.5, 0.5, 0.5): "pads", (0.08, 0.20, 0.14): "mask", (1.0, 1.0, 1.0): "silk",
}
# KiCad leaves 0.015 mm between copper and mask, which flickers at normal viewing distance. Display only.
LIFT = {"mask": 0.08, "silk": 0.12}
BODY = {"body": "led", "window": "window", "cathode_mark": "mark", "housing": "connector"}


def main(source, target):
    doc, blob = glb.read(source)
    materials = [tuple(m["pbrMetallicRoughness"]["baseColorFactor"]) for m in doc["materials"]]
    found = {}
    # The export is y-up with the assembled face up and parts seated at 'seat'; in the lamp that face looks down.
    refs = {f"{n}" for n in CONTRACT["variants"]["L12"]["fitted"]}
    seat = None

    def visit(index, world, ref, label):
        nonlocal seat
        node = doc["nodes"][index]
        name = node.get("name") or ""
        world = world @ glb.matrix(node)
        if name in refs:
            ref = name
            height = world[1, 3] * 1000
            if seat is not None and abs(seat - height) > 1e-3:
                sys.exit(f"{ref} is not on the common assembly face")
            seat = height
        elif name and not name.startswith("=>"):
            label = name
        if "mesh" in node:
            for material, corners in glb.triangles(doc, blob, node["mesh"]):
                points = (corners @ world[:3, :3].T + world[:3, 3]) * 1000
                color = materials[material]
                if ref is None:
                    kind = CAD_COLOR[tuple(round(c, 2) for c in color[:3])]
                    part = f"board~{kind}"
                elif ref == "D13" or ref[0] == "R":
                    light = max(color[:3]) > 0.3
                    white = ref[0] == "R" and color[0] > 0.7
                    kind = ("marking" if white else "terminal") if light else {"D": "diode", "R": "resistor"}[ref[0]]
                    part = f"{ref}~{kind}"
                else:
                    kind = BODY[label]
                    part = f"{ref}~{kind}"
                found.setdefault((part, kind), []).append(points)
        for child in node.get("children", []):
            visit(child, world, ref, label)

    for root in doc["scenes"][0]["nodes"]:
        visit(root, np.eye(4), None, None)
    if {p.split("~")[0] for p, _ in found} != refs | {"board"}:
        sys.exit("the export does not hold exactly the L12 parts and the board")
    parts = []
    for (part, kind), chunks in found.items():
        points = np.concatenate(chunks)
        x, y, z = points[..., 0], points[..., 1], points[..., 2]
        y = y + np.where(y > seat / 2, 1, -1) * LIFT.get(kind, 0)
        parts.append((part, kind, np.stack([XC - x, RING_BOTTOM + seat - y, z - YC], axis=-1)))
    glb.write(target, parts, MATERIALS)
    print(f"{target.name}: {len(parts)} pieces, {sum(len(p[2]) for p in parts)} triangles, {target.stat().st_size} bytes")


main(Path(sys.argv[1]), Path(sys.argv[2]))
