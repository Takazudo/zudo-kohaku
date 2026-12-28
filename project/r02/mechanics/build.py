"""Write every exchange file of the R02 mechanics into out/. Usage: build.py [output directory]"""
import os
import re
import sys
from pathlib import Path

import cadquery as cq
import ezdxf
from ezdxf import units

sys.path.insert(0, str(Path(__file__).resolve().parent))
import artwork
import model as m

COLOURS = {"case": (.10, .10, .11), "lid": (.14, .14, .15), "spacer": (.12, .12, .13), "acrylic": (.80, .92, 1, .35), "bottom-art": (.05, .07, .08), "top-frame": (.05, .07, .08),
           "ring": (.18, .37, .36), "leds": (.95, .75, .35), "j1-header": (.93, .87, .73), "j1-plug": (1, 1, 1), "holder": (.2, .2, .22), "lever": (.6, .35, .1), "wires": (.7, .2, .15),
           "fasteners": (.80, .65, .30), "feet": (.3, .3, .3)}
PRINTED = ("case", "lid", "spacer")


def fix_hash_seed():
    """ezdxf writes some objects in set order, so restart once with a fixed hash seed to keep the bytes stable."""
    if os.environ.get("PYTHONHASHSEED") != "0":
        os.execve(sys.executable, [sys.executable, "-B", *sys.argv], {**os.environ, "PYTHONHASHSEED": "0"})


def step(shape, path):
    cq.exporters.export(shape, str(path))
    fix_step(path)


def fix_step(path):
    """Drop the export time and OCC's session counter so that a rebuild gives the same bytes."""
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d'", "'2000-01-01T00:00:00'", text)
    text = re.sub(r"Open CASCADE STEP translator [\d.]+ [\d.]+", "Kohaku R02", text)
    path.write_text(text, encoding="utf-8")


def acrylic_dxf(path, art, radius, mirrored):
    # Fixed metadata: ezdxf would otherwise store the time and random identifiers.
    ezdxf.options.write_fixed_meta_data_for_testing = True
    doc = ezdxf.new("R2010", setup=False, units=units.MM)
    for name, colour in (("CUT", 1), ("ENGRAVE_LINE", 5), ("ENGRAVE_FILL", 3)):
        doc.layers.add(name, color=colour)
    space, k = doc.modelspace(), -1 if mirrored else 1
    space.add_circle((0, 0), radius, dxfattribs={"layer": "CUT"})
    for width, pts, closed in art.strokes:
        space.add_lwpolyline([(k * x, y) for x, y in pts], close=closed, dxfattribs={"layer": "ENGRAVE_LINE", "const_width": width})
    for pts in art.fills:
        space.add_lwpolyline([(k * x, y) for x, y in pts], close=True, dxfattribs={"layer": "ENGRAVE_FILL"})
    doc.saveas(path)


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    shapes = m.parts()
    for name in m.MADE:
        step(shapes[name], out / f"{name}.step")
    for name in PRINTED:
        cq.exporters.export(shapes[name], str(out / f"{name}.stl"), tolerance=0.05, angularTolerance=0.1)
    assembly = cq.Assembly(name="kohaku-r02")
    for name, shape in shapes.items():
        label = name if name in m.MADE else f"{name}-envelope"
        assembly.add(shape, name=label, color=cq.Color(*COLOURS[name]))
    assembly.export(str(out / "assembly.step"))
    fix_step(out / "assembly.step")
    koi, radius = artwork.koi_pair(), m.C["mechanical"]["acrylic"]["diameter"] / 2
    acrylic_dxf(out / "acrylic-top-view.dxf", koi, radius, False)
    acrylic_dxf(out / "acrylic-engraving-side.dxf", koi, radius, True)
    cut = f'<circle id="cut" r="{radius:g}" fill="none" stroke="#e00" stroke-width="0.1"/>'
    (out / "acrylic-top-view.svg").write_text(artwork.svg(koi, radius + 1, cut, background=None, colour="#000"), encoding="utf-8")


if __name__ == "__main__":
    fix_hash_seed()
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent / "out")
