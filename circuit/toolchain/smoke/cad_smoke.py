"""Read KiCad's STEP file with CadQuery, then write and re-read each exchange format."""

import json
import math
import sys
from pathlib import Path

import cadquery as cq
import ezdxf

OUT = Path(sys.argv[1])
WANT = json.loads((Path(__file__).resolve().parent.parent / "toolchain.json").read_text())["mechanical"]


def check(label, condition, detail=""):
    print(f"{'ok  ' if condition else 'FAIL'} {label}{f': {detail}' if detail else ''}")
    if not condition:
        sys.exit(1)


check("CadQuery version", cq.__version__ == WANT["cadquery"], cq.__version__)
runs = [cq.importers.importStep(str(OUT / run / "smoke.step")).solids().vals() for run in ("run1", "run2")]
solids = runs[0]
shapes = [sorted((round(s.Volume(), 6), *(round(c, 6) for c in s.Center().toTuple())) for s in run) for run in runs]
check("repeat STEP export has the same solids", shapes[0] == shapes[1], f"{len(solids)} solids")
largest = max(solids, key=lambda s: s.BoundingBox().xlen)
box = largest.BoundingBox()
check("KiCad STEP board body", abs(box.xlen - 30) < 0.01 and abs(box.ylen - 20) < 0.01, f"{box.xlen:.3f} x {box.ylen:.3f} x {box.zlen:.3f} mm")
reduced = cq.importers.importStep(str(OUT / "run1/one-led.step")).solids().size()
check("variant STEP leaves out unfitted parts", (len(solids), reduced) == (6, 4), f"{len(solids)} solids, one-led {reduced}")

disc = cq.Workplane("XY").circle(20).circle(8).extrude(3).faces(">Z").workplane().polarArray(14, 0, 360, 6).hole(3.2)
volume = disc.val().Volume()
clash = disc.intersect(cq.Workplane("XY").circle(10).extrude(3)).val().Volume()
check("interference volume", abs(clash - math.pi * (10**2 - 8**2) * 3) < 1e-3, f"{clash:.3f} mm3")
for name in ("disc.step", "disc.stl", "disc.svg"):
    cq.exporters.export(disc, str(OUT / name))
# Export a face: a Workplane.section() writes an empty DXF without an error.
cq.exporters.export(disc.faces("<Z"), str(OUT / "disc.dxf"))
back = cq.importers.importStep(str(OUT / "disc.step")).val().Volume()
check("STEP round trip", abs(back - volume) < 1e-3, f"{back:.3f} mm3")
circles = sorted(round(e.dxf.radius, 3) for e in ezdxf.readfile(OUT / "disc.dxf").modelspace().query("CIRCLE"))
check("DXF circles in mm", circles == [1.6] * 6 + [8.0, 20.0], str(circles))
for name in ("disc.stl", "disc.svg"):
    check(name, (OUT / name).stat().st_size > 500, f"{(OUT / name).stat().st_size} bytes")
