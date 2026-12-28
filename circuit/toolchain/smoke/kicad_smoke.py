"""Exercise the pinned KiCad on the smoke fixture. Run through ../smoke.sh, inside the image."""

import csv
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]).resolve()
WANT = json.loads((HERE.parent / "toolchain.json").read_text())["kicad"]["version"]
VARIANT = "one-led"
ALL = {"J1", "R1", "R2", "D1", "D2"}
FITTED = {"": ALL, VARIANT: {"J1", "R1", "D1"}}


def cli(*args, ok=True):
    r = subprocess.run(["kicad-cli", *map(str, args)], cwd=OUT, capture_output=True, text=True)
    if ok and r.returncode:
        sys.exit(f"FAIL kicad-cli {args}: exit {r.returncode}\n{r.stdout}{r.stderr}")
    return r


def check(label, condition, detail=""):
    print(f"{'ok  ' if condition else 'FAIL'} {label}{f': {detail}' if detail else ''}")
    if not condition:
        sys.exit(1)


def rules(kind, source, report):
    command = ["sch", "erc"] if kind == "erc" else ["pcb", "drc", "--schematic-parity"]
    r = cli(*command, "--format", "json", "--severity-all", "--exit-code-violations", "-o", report, source, ok=False)
    data = json.loads((OUT / report).read_text())
    found = [v["type"] for sheet in data.get("sheets", []) for v in sheet["violations"]]
    for key in ("violations", "unconnected_items", "schematic_parity"):
        found += [v["type"] for v in data.get(key, [])]
    return r.returncode, sorted(found)


def references(path):
    with open(OUT / path, newline="") as f:
        return {row["Ref"] for row in csv.DictReader(f)}


def exports(folder):
    (OUT / folder).mkdir()
    cli("pcb", "export", "gerbers", "--check-zones", "-o", f"{folder}/fab/", "smoke.kicad_pcb")
    cli("pcb", "export", "drill", "--excellon-separate-th", "-o", f"{folder}/fab/", "smoke.kicad_pcb")
    for name in FITTED:
        variant = ["--variant", name] if name else []
        stem = f"{folder}/{name or 'default'}"
        cli("pcb", "export", "pos", "--format", "csv", "--units", "mm", "--exclude-dnp", *variant, "-o", f"{stem}-pos.csv", "smoke.kicad_pcb")
        cli("sch", "export", "bom", "--fields", "Reference,Value,Footprint", "--labels", "Ref,Value,Footprint", "--group-by", "", "--exclude-dnp", *variant, "-o", f"{stem}-bom.csv", "smoke.kicad_sch")
    cli("pcb", "export", "step", "--subst-models", "-o", f"{folder}/smoke.step", "smoke.kicad_pcb")
    # --variant alone still exports the parts that the variant does not fit.
    cli("pcb", "export", "step", "--subst-models", "--no-dnp", "--variant", VARIANT, "-o", f"{folder}/{VARIANT}.step", "smoke.kicad_pcb")


def normalized(path):
    """Drop the timestamps that KiCad writes into every output."""
    return re.sub(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d([+-]\d\d:?\d\d|Z)?", "TIME", path.read_text())


version = cli("version").stdout.strip()
check("kicad-cli version", version == WANT, version)

for kind, source in (("erc", "smoke.kicad_sch"), ("drc", "smoke.kicad_pcb")):
    code, found = rules(kind, source, f"{kind}.json")
    check(f"{kind} clean", code == 0 and not found, ", ".join(found) or "0 violations")

# The checks must also be able to fail.
sch = (OUT / "smoke.kicad_sch").read_text()
(OUT / "bad.kicad_sch").write_text(re.sub(r'\(global_label "A1".*\n', "", sch, count=1))
code, found = rules("erc", "bad.kicad_sch", "bad-erc.json")
check("erc detects a removed label", code != 0 and "pin_not_connected" in found, ", ".join(found))

import pcbnew  # noqa: E402

brd = pcbnew.LoadBoard(str(OUT / "smoke.kicad_pcb"))
brd.FindFootprintByReference("R1").Move(pcbnew.VECTOR2I(0, pcbnew.FromMM(2)))
pcbnew.SaveBoard(str(OUT / "bad.kicad_pcb"), brd)
code, found = rules("drc", "bad.kicad_pcb", "bad-drc.json")
check("drc detects a moved part", code != 0 and "unconnected_items" in found, ", ".join(sorted(set(found))))

exports("run1")
exports("run2")
layers = {p.name for p in (OUT / "run1/fab").glob("*.g*")}
wanted = {"smoke-F_Cu.gtl", "smoke-B_Cu.gbl", "smoke-F_Mask.gts", "smoke-B_Mask.gbs", "smoke-F_Paste.gtp", "smoke-Edge_Cuts.gm1"}
check("gerber layers", wanted <= layers, f"{len(layers)} files")
drill = (OUT / "run1/fab/smoke-PTH.drl").read_text()
holes = len(re.findall(r"^X", drill, re.M))
check("drill hits", holes == 4, f"{holes} (2 header pins, 2 vias)")
for name, fitted in FITTED.items():
    label = name or "default"
    pos, bom = references(f"run1/{label}-pos.csv"), references(f"run1/{label}-bom.csv")
    check(f"CPL and BOM agree, variant {label}", pos == bom == fitted, " ".join(sorted(pos)))

# STEP is compared by geometry in cad_smoke.py: KiCad writes its colour entities in a varying order.
files = sorted(p.relative_to(OUT / "run1") for p in (OUT / "run1").rglob("*") if p.is_file() and p.suffix != ".step")
differs = [str(f) for f in files if normalized(OUT / "run1" / f) != normalized(OUT / "run2" / f)]
check("repeat export matches without timestamps", not differs, ", ".join(differs) or f"{len(files)} files")
