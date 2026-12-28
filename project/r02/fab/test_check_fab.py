"""The manufacturing-file check must reject damaged exports."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_fab as c  # noqa: E402

FILES = c.load()
G = "ring/gerber/kohaku-ring-panel"


def edit(name, pattern, new, count=1):
    def change(files):
        files[name], n = re.subn(pattern, new, files[name], count=count, flags=re.M)
        assert n, f"{pattern} not found in {name}"
    return change


def turned(name, ref, degrees):
    def change(files):
        old = re.search(rf"^{ref},.*,([\d.]+)$", files[name], re.M)
        edit(name, rf"^({ref},.*,)[\d.]+$", rf"\g<1>{(float(old[1]) + degrees) % 360:.2f}")(files)
    return change


def shifted(name, ref, dx):
    def change(files):
        old = re.search(rf"^{ref},([\d.]+)", files[name], re.M)
        edit(name, rf"^{ref},[\d.]+", f"{ref},{float(old[1]) + dx:.4f}")(files)
    return change


def drop(name):
    return lambda files: files.pop(name)


def swap(a, b):
    def change(files):
        files[a], files[b] = files[b], files[a]
    return change


BAD = {
    "LED reversed in the CPL": turned("ring/L12-cpl.csv", "D5", 180),
    "LED reversed in the L6 CPL": turned("ring/L6-cpl.csv", "D7", 180),
    "LED a quarter turn off": turned("ring/L12-cpl.csv", "D1", 90),
    "D13 reversed": turned("ring/L12-cpl.csv", "D13", 180),
    "J1 with KiCad's own rotation": turned("ring/L12-cpl.csv", "J1", 180),
    "resistor a quarter turn off": turned("ring/L12-cpl.csv", "R4", 90),
    "part 0.3 mm off": shifted("ring/L12-cpl.csv", "D9", 0.3),
    "part on the wrong side": edit("ring/L12-cpl.csv", r"^(D2,.*),Top,", r"\1,Bottom,"),
    "part missing from the CPL": edit("ring/L12-cpl.csv", r"^R7,.*\n", ""),
    "part missing from the BOM": edit("ring/L12-bom.csv", ",D12", ""),
    "unfitted LED in the L6 BOM": edit("ring/L6-bom.csv", "D1,D3", "D1,D2,D3"),
    "wrong order code": edit("ring/L12-bom.csv", "C5440667", "C2843774"),
    "variants exchanged": swap("ring/L12-cpl.csv", "ring/L6-cpl.csv"),
    "renamed CPL column": edit("ring/L12-cpl.csv", "Mid X", "PosX"),
    "LED net exchanged on the copper": edit(f"{G}-F_Cu.gtl", r"(%TO\.P,D4,1\*%\n%TO\.N,)GND", r"\1LED4_A"),
    "paste opening missing": edit(f"{G}-F_Paste.gtp", r"^X\d+Y\d+D03\*\n", ""),
    "paste on a test pad": edit(f"{G}-F_Paste.gtp", r"^M02\*", "D10*\nX80000000Y80000000D03*\nM02*"),
    "mask opening missing": edit(f"{G}-F_Mask.gts", r"^X\d+Y\d+D03\*\n", ""),
    "extra opening on the back": edit(f"{G}-B_Mask.gbs", r"^M02\*", "X80000000Y80000000D03*\nM02*"),
    "mask layers exchanged": swap(f"{G}-F_Mask.gts", f"{G}-B_Mask.gbs"),
    "screw hole too small": edit(f"{G}-NPTH.drl", r"C3\.400", "C3.000"),
    "perforation missing": edit(f"{G}-NPTH.drl", r"^X.*\n", ""),
    "via drill changed": edit(f"{G}-PTH.drl", r"C0\.300", "C0.200"),
    "outline moved": edit(f"{G}-Edge_Cuts.gm1", "X160000000Y160000000", "X161000000Y160000000"),
    "opening left unclosed": edit("bottom-art-candidate/gerber/bottom-art-Edge_Cuts.gm1", r"^X149394500Y-64553800D01", "X149494500Y-64553800D01"),
    "truncated Gerber": edit(f"{G}-F_Cu.gtl", r"^M02\*", ""),
    "layer file missing": drop(f"{G}-B_Cu.gbl"),
    "DRC finding hidden in the record": edit("rules.json", r"DRC\": 0", 'DRC": 1'),
    "other KiCad version": edit("rules.json", r"10\.0\.\d+", "9.0.9"),
    "art board hole moved": edit("top-frame-candidate/gerber/top-frame-NPTH.drl", r"^X[\d.]+", "X160.0"),
    "gold without copper": edit("bottom-art-candidate/gerber/bottom-art-F_Mask.gts", r"^X\d+Y-\d+D01\*", "X100000000Y-100000000D01*"),
    "copper on the back of an art board": edit("bottom-art-candidate/gerber/bottom-art-B_Cu.gbl", r"^M02\*", "%ADD10C,1.000000*%\nD10*\nX100000000Y-100000000D03*\nM02*"),
}


class CheckFab(unittest.TestCase):
    def test_committed_files_pass(self):
        c.validate(dict(FILES))

    def test_damage_is_rejected(self):
        for label, change in BAD.items():
            with self.subTest(label):
                files = dict(FILES)
                change(files)
                self.assertNotEqual(files, FILES)
                with self.assertRaises((ValueError, KeyError)) as caught:
                    c.validate(files)
                self.assertNotIsInstance(caught.exception, AssertionError)


if __name__ == "__main__":
    unittest.main()
