"""Provisional 3D bodies of the LED and J1, from the dimensions in contract.json. They are not vendor models.

Run with circuit/toolchain/cad-python.sh project/r02/ring/make_models.py
"""

import json
from pathlib import Path

import cadquery as cq

HERE = Path(__file__).resolve().parent
PARTS = json.loads((HERE.parent / "contract.json").read_text(encoding="utf-8"))["parts"]
LED, CONN = PARTS["LED"], PARTS["CONN"]
OUT = HERE / "kicad/kohaku-ring.3dshapes"
OUT.mkdir(parents=True, exist_ok=True)

length, depth, height = (LED["body"][k] for k in ("length", "depth", "height"))
# The model axis is y-up: the emitting side, -Y in the footprint, is +Y here.
front = LED["emittingFaceFromPadCenter"]
low, high = LED["windowHeightFromBoard"]
body = cq.Workplane("XY").box(length, depth, height, centered=(True, False, False)).translate((0, front - depth, 0))
window = (cq.Workplane("XY").box(LED["windowWidth"], 0.3, high - low, centered=(True, False, False))
          .translate((0, front - 0.3, low)))
mark = cq.Workplane("XY").box(0.4, 0.4, 0.02, centered=(True, True, False)).translate((length / 2 - 0.4, front - depth + 0.4, height - 0.02))
model = cq.Assembly(name="XL-4008WWC-provisional")
model.add(body.cut(window).cut(mark), name="body", color=cq.Color(0.93, 0.93, 0.9))
model.add(window, name="window", color=cq.Color(1.0, 0.82, 0.35))
model.add(mark, name="cathode_mark", color=cq.Color(0.1, 0.5, 0.2))
model.export(str(OUT / "LED_XL-4008WWC.step"))

# Solid housing envelope: the pin cavity is left out, so interference checks stay on the safe side.
size, (cx, cy) = CONN["body"], CONN["bodyCenterLocal"]
housing = (cq.Workplane("XY").box(size["width"], size["depth"], size["height"], centered=(True, True, False))
           .translate((cx, -cy, 0)))
header = cq.Assembly(name="B2B-PH-SM4-TB-provisional")
header.add(housing, name="housing", color=cq.Color(0.9, 0.87, 0.78))
header.export(str(OUT / f'{CONN["footprint"]}.step'))
