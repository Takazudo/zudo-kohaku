"""The manufacturing-file check must reject damaged exports."""
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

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
    "all silkscreen missing": edit(f"{G}-F_Silkscreen.gto", r"^X\S+D0[12]\*\n", "", 0),
    "one cathode mark missing": edit(f"{G}-F_Silkscreen.gto", r"^%TO\.C,D6\*%\n(X.*\n|D10\*\n)+", ""),
    "cathode mark beside the anode": edit(f"{G}-F_Silkscreen.gto", "%TO.C,D1*%".replace(".", r"\.").replace("*", r"\*"), "%TO.C,D1*%\nD10*\nX22000000Y99000000D02*\nX23000000Y99000000D01*"),
    "J1 pin 1 line missing": edit(f"{G}-F_Silkscreen.gto", r"^%TO\.C,J1\*%\n(X.*\n|D10\*\n)+", ""),
    "J1 pin numbers missing": edit(f"{G}-F_Silkscreen.gto", r"(APERTURE END LIST\*\n)([XDG].*\n)+", r"\1"),
    "mask opening too wide": edit(f"{G}-F_Mask.gts", r"RotRect,1\.600000X1\.100000", "RotRect,2.000000X1.500000"),
    "fiducial opening too small": edit(f"{G}-F_Mask.gts", r"^(%ADD\d+C),2\.000000", r"\1,1.000000"),
    "outline arcs reversed": edit(f"{G}-Edge_Cuts.gm1", r"^G02\*", "G03*"),
    "all outline arcs reversed": edit(f"{G}-Edge_Cuts.gm1", r"^G02\*", "G03*", 0),
    "arc centre moved": edit(f"{G}-Edge_Cuts.gm1", r"I71817906", "I76817906"),
    "J1 opening corner reversed": edit("bottom-art-candidate/gerber/bottom-art-Edge_Cuts.gm1", r"G02\*(\nX\S+I500000)", r"G03*\1"),
    "via moved": edit(f"{G}-PTH.drl", r"^X20\.387", "X20.887"),
    "tracks deleted": edit(f"{G}-F_Cu.gtl", r"^X\S+D01\*\n", "", 0),
    "one track deleted": edit(f"{G}-F_Cu.gtl", r"^X\S+D02\*\nX\S+D01\*\n", ""),
    "slot sides run the long way": lambda files: files.update({f"{G}-Edge_Cuts.gm1": re.sub(r"G02\*(\nX\S+I-?\d{8}J)", r"G03*\1", files[f"{G}-Edge_Cuts.gm1"])}),
    "shorting track added": edit(f"{G}-F_Cu.gtl", r"^M02\*", "D10*\nX20000000Y90000000D02*\nX30000000Y120000000D01*\nM02*"),
    "back copper deleted": edit(f"{G}-B_Cu.gbl", r"^G36\*\n(.*\n)*?G37\*\n", "", 0),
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

    def test_old_export_is_neither_accepted_nor_packed(self):
        for group, name in (("inputs", "project/r02/ring/kicad/kohaku-ring-panel.kicad_pcb"), ("inputs", "project/r02/contract.json"), ("outputs", "cost.csv")):
            state = c.pack.export_state()
            state[group][name] = "0" * 64
            for check_only in (True, False):
                with self.subTest(name, check_only=check_only), mock.patch.object(c.pack, "export_state", return_value=state):
                    with self.assertRaisesRegex(ValueError, "cad:fab --write"):
                        c.pack.main(Path("/nonexistent"), check_only)


if __name__ == "__main__":
    unittest.main()
