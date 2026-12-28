"""Check the committed ring project with the pinned KiCad: rebuild, ERC, DRC, netlist, BOM and CPL.

Run through verify.sh. Exports go to .circuit-cache and are test output, not a manufacturing package.
"""

import csv
import json
import math
import re
import shutil
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import pcbnew

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]).resolve()
SRC = HERE / "kicad"
D = json.loads((HERE.parent / "contract.json").read_text(encoding="utf-8"))
C = json.loads((HERE / "ring.json").read_text(encoding="utf-8"))
RING, PANEL = "kohaku-ring", "kohaku-ring-panel"
IGNORE = shutil.ignore_patterns("*.kicad_prl", "fp-info-cache")


def cli(*args, ok=True, cwd):
    r = subprocess.run(["kicad-cli", *map(str, args)], cwd=cwd, capture_output=True, text=True)
    if ok and r.returncode:
        sys.exit(f"FAIL kicad-cli {args}: exit {r.returncode}\n{r.stdout}{r.stderr}")
    return r


def check(label, condition, detail=""):
    print(f"{'ok  ' if condition else 'FAIL'} {label}{f': {detail}' if detail else ''}")
    if not condition:
        sys.exit(1)


def rules(source, folder, parity=True):
    report = OUT / f"{folder.name}-{Path(source).stem}-{Path(source).suffix[1:]}.json"
    sch = source.endswith("_sch")
    command = ["sch", "erc"] if sch else ["pcb", "drc", *(["--schematic-parity"] if parity else [])]
    r = cli(*command, "--format", "json", "--severity-all", "--exit-code-violations", "-o", report, source, ok=False, cwd=folder)
    data = json.loads(report.read_text())
    found = [v for sheet in data.get("sheets", []) for v in sheet["violations"]]
    for key in ("violations", "unconnected_items", "schematic_parity"):
        found += data.get(key, [])
    return r.returncode, sorted({v["type"] for v in found}), len(found)


def copy(name):
    shutil.copytree(SRC, OUT / name, ignore=IGNORE)
    return OUT / name


work = copy("work")

rebuilt = OUT / "rebuilt"
subprocess.run([sys.executable, "-B", str(HERE / "build_ring.py"), str(rebuilt)], check=True, stdout=subprocess.DEVNULL)
names = lambda root: {p.relative_to(root) for p in root.rglob("*") if p.is_file() and p.suffix != ".kicad_prl" and p.name != "fp-info-cache"}
stale = sorted(str(f) for f in names(work) | names(rebuilt)
               if not ((work / f).exists() and (rebuilt / f).exists() and (work / f).read_bytes() == (rebuilt / f).read_bytes()))
check("committed files match the generator", not stale, ", ".join(stale) or f"{len(names(work))} files")

for source, parity in ((f"{RING}.kicad_sch", True), (f"{RING}.kicad_pcb", True), (f"{PANEL}.kicad_pcb", False)):
    code, kinds, count = rules(source, work, parity)
    check(f"{'ERC' if source.endswith('sch') else 'DRC'} {source}", code == 0 and not count, f"{count} findings {kinds or ''}")

# The same checks must fail on broken input.
bad = copy("bad")
text = (bad / f"{RING}.kicad_sch").read_text()
(bad / f"{RING}.kicad_sch").write_text(re.sub(r"\(no_connect .*\n", "", text, count=1))
code, kinds, _ = rules(f"{RING}.kicad_sch", bad)
check("ERC detects a missing no-connect mark", code != 0 and "pin_not_connected" in kinds, ", ".join(kinds))
shutil.copy(work / f"{RING}.kicad_sch", bad)
brd = pcbnew.LoadBoard(str(bad / f"{RING}.kicad_pcb"))
led = brd.FindFootprintByReference("D1")
led.SetOrientationDegrees(led.GetOrientationDegrees() + 180)
pcbnew.SaveBoard(str(bad / f"{RING}.kicad_pcb"), brd)
code, kinds, _ = rules(f"{RING}.kicad_pcb", bad)
check("DRC detects a reversed LED", code != 0 and "shorting_items" in kinds, ", ".join(kinds))

cli("sch", "export", "netlist", "--format", "kicadsexpr", "-o", OUT / "ring.net", f"{RING}.kicad_sch", cwd=work)
netlist = defaultdict(set)
for part in re.split(r"\(net\s", (OUT / "ring.net").read_text().split("(nets", 1)[1])[1:]:
    name = re.search(r'\(name "([^"]*)"\)', part).group(1)
    netlist[name] |= set(re.findall(r'\(node\s+\(ref "([^"]+)"\)\s+\(pin "([^"]+)"\)', part))
want = defaultdict(set)
for ref, pins in D["circuit"]["connections"].items():
    refs = [f"{ref[0]}{n}" for n in range(1, 13)] if "-" in ref else [ref]
    for r in refs:
        for pin, net in pins.items():
            if pin != "MP":
                want[net.replace("LEDn", "LED" + r[1:])].add((r, pin))
for ref, t in C["testPads"].items():
    want[t["net"]].add((ref, "1"))
loose = {n: v for n, v in netlist.items() if n.startswith("unconnected-")}
check("only the J1 fixing tab is unconnected", list(loose.values()) == [{("J1", "MP")}])
check("schematic netlist equals the contract",
      {n: v for n, v in netlist.items() if n not in loose} == dict(want) and set(want) == set(D["circuit"]["nets"]), f"{len(want)} nets")

fab = OUT / "exports"
fab.mkdir()
cli("pcb", "export", "gerbers", "--check-zones", "-o", f"{fab}/", f"{PANEL}.kicad_pcb", cwd=work)
cli("pcb", "export", "drill", "--excellon-separate-th", "-o", f"{fab}/", f"{PANEL}.kicad_pcb", cwd=work)
hits = {k: len(re.findall(r"^X", (fab / f"{PANEL}-{k}.drl").read_text(), re.M)) for k in ("PTH", "NPTH")}
p = C["panel"]
npth = D["placement"]["screws"]["count"] + len(p["toolingHoles"]) + p["tabs"]["count"] * p["mouseBites"]["count"]
check("drill hits", hits == {"PTH": 13, "NPTH": npth}, str(hits))


def rows(path):
    with open(path, newline="") as f:
        return {row["Ref"]: row for row in csv.DictReader(f)}


kinds = {"D13": "DIO", "J1": "CONN"}
for name in ("L12", "L6"):
    variant = [] if name == "L12" else ["--variant", name]
    pos, bom = fab / f"{name}-cpl.csv", fab / f"{name}-bom.csv"
    cli("pcb", "export", "pos", "--format", "csv", "--units", "mm", "--side", "both", "--use-drill-file-origin", "--exclude-dnp",
        *variant, "-o", pos, f"{PANEL}.kicad_pcb", cwd=work)
    cli("sch", "export", "bom", "--fields", "Reference,Value,Footprint,MPN,LCSC", "--labels", "Ref,Value,Footprint,MPN,LCSC",
        "--group-by", "", "--exclude-dnp", *variant, "-o", bom, f"{RING}.kicad_sch", cwd=work)
    pos, bom, fitted = rows(pos), rows(bom), set(D["variants"][name]["fitted"])
    check(f"{name} BOM = CPL = contract", set(pos) == set(bom) == fitted, f"{len(fitted)} parts")
    for ref in fitted:
        part = D["parts"][kinds.get(ref, "LED" if ref[0] == "D" else "RES")]
        if (bom[ref]["MPN"], bom[ref]["LCSC"]) != (part["mpn"], part["lcsc"]) or pos[ref]["Side"] != "top":
            check(f"{name} {ref} identity and side", False)
    at = D["placement"]["leds"]
    for n in (int(r[1:]) for r in fitted if r[0] == "D" and r != "D13"):
        theta = math.radians(at["firstDeg"] + (n - 1) * at["pitchDeg"])
        # CPL origin is the lower left panel corner with y up, seen on the assembled face.
        x = p["size"][0] / 2 - at["padCenterRadius"] * math.cos(theta)
        y = p["size"][1] / 2 + at["padCenterRadius"] * math.sin(theta)
        row = pos[f"D{n}"]
        if math.dist((x, y), (float(row["PosX"]), float(row["PosY"]))) > 0.01:
            check(f"{name} D{n} position", False, f"{row['PosX']}, {row['PosY']}")
    print(f"ok   {name} identities, side and LED coordinates")
print("Digital checks only. JLCPCB placement preview, DFM and physical tests: NOT RUN.")
