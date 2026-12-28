"""Export the JLCPCB files of the three R02 boards with the pinned KiCad. Run through verify.sh or kicad.sh.

Usage: build_fab.py [output directory]. Every board is exported from a scratch copy after a clean ERC and DRC.
"""
import csv
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
R02 = HERE.parent
REPO = R02.parents[1]
LIB = json.loads((HERE / "jlc-library.json").read_text(encoding="utf-8"))
RING, PANEL = "kohaku-ring", "kohaku-ring-panel"
# Written into every file in place of the export time, so that a rebuild gives the same bytes. Change it with the data.
STAMP = "2026-12-29T00:00:00+00:00"
COPPER = ["F.Cu", "B.Cu", "F.Mask", "B.Mask", "F.SilkS", "B.SilkS", "Edge.Cuts"]


def cli(*args, cwd):
    r = subprocess.run(["kicad-cli", *map(str, args)], cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"FAIL kicad-cli {args}: exit {r.returncode}\n{r.stdout}{r.stderr}")
    return r.stdout


def rules(source, folder, parity):
    """Return the number of ERC or DRC findings; every severity counts."""
    report = folder / "rules.json"
    command = ["sch", "erc"] if source.endswith("_sch") else ["pcb", "drc", *(["--schematic-parity"] if parity else [])]
    cli(*command, "--format", "json", "--severity-all", "-o", report, source, cwd=folder)
    data = json.loads(report.read_text())
    found = [v for sheet in data.get("sheets", []) for v in sheet["violations"]]
    for key in ("violations", "unconnected_items", "schematic_parity"):
        found += data.get(key, [])
    report.unlink()
    if found:
        sys.exit(f"FAIL {source}: {len(found)} findings {sorted({v['type'] for v in found})}")
    return len(found)


def undate(folder):
    """Replace the export time, the only part of these files that changes between runs."""
    for path in folder.iterdir():
        text = path.read_text(encoding="utf-8")
        text = re.sub(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:[+-]\d\d:?\d\d|Z)?", STAMP, text)
        path.write_text(text, encoding="utf-8", newline="\n")


def join_outline(path):
    """Make outline ends that KiCad rounds a few nanometres apart meet exactly.

    Outline viewers built on exact matching (tracespace, gerbonara) otherwise draw chords across the slots.
    """
    seen = []

    def snap(m):
        x, y = int(m[1]), int(m[2])
        near = next((p for p in seen if abs(p[0] - x) <= 100 and abs(p[1] - y) <= 100), None)
        if near is None:
            near = (x, y)
            seen.append(near)
        return f"X{near[0]}Y{near[1]}"

    path.write_text(re.sub(r"^X(-?\d+)Y(-?\d+)", snap, path.read_text(), flags=re.M), encoding="utf-8", newline="\n")


def gerbers(board, out, layers, origin=False):
    out.mkdir(parents=True)
    cli("pcb", "export", "gerbers", "--layers", ",".join(layers), "--check-zones", *(["--use-drill-file-origin"] if origin else []),
        "-o", f"{out}/", board.name, cwd=board.parent)
    cli("pcb", "export", "drill", "--excellon-separate-th", *(["--drill-origin", "plot"] if origin else []),
        "-o", f"{out}/", board.name, cwd=board.parent)
    for job in out.glob("*.gbrjob"):
        job.unlink()
    # The decorative boards have no plated hole, and an empty drill file can only confuse the order form.
    for drill in out.glob("*-PTH.drl"):
        if not re.search(r"^X", drill.read_text(), re.M):
            drill.unlink()
    join_outline(next(out.glob("*-Edge_Cuts.gm1")))
    undate(out)


def table(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def natural(ref):
    return re.sub(r"\d+", "", ref), int(re.sub(r"\D+", "", ref))


def placement(work, out, name):
    """BOM from the schematic, CPL from the panel board, each through the same KiCad variant."""
    variant = [] if name == "L12" else ["--variant", name]
    raw = work / "raw.csv"
    cli("sch", "export", "bom", "--fields", "Reference,MPN,LCSC", "--labels", "Ref,MPN,LCSC", "--group-by", "", "--exclude-dnp",
        *variant, "-o", raw, f"{RING}.kicad_sch", cwd=work)
    groups = {}
    for row in csv.DictReader(raw.open(newline="")):
        groups.setdefault((row["LCSC"], row["MPN"]), []).append(row["Ref"])
    order = sorted(((code, mpn, sorted(refs, key=natural)) for (code, mpn), refs in groups.items()), key=lambda g: natural(g[2][0]))
    table(out / f"{name}-bom.csv", ["Comment", "Designator", "Footprint", "JLCPCB Part #"],
          [[mpn, ",".join(refs), LIB["parts"][code]["bomFootprint"], code] for code, mpn, refs in order])
    cli("pcb", "export", "pos", "--format", "csv", "--units", "mm", "--side", "both", "--use-drill-file-origin", "--exclude-dnp",
        *variant, "-o", raw, f"{PANEL}.kicad_pcb", cwd=work)
    codes = {ref: code for code, _, refs in order for ref in refs}
    rows = []
    for row in sorted(csv.DictReader(raw.open(newline="")), key=lambda r: natural(r["Ref"])):
        turn = LIB["parts"][codes[row["Ref"]]]["rotationFromKicad"]
        rows.append([row["Ref"], f"{float(row['PosX']):.4f}", f"{float(row['PosY']):.4f}",
                     {"top": "Top", "bottom": "Bottom"}[row["Side"]], f"{(float(row['Rot']) + turn) % 360:.2f}"])
    table(out / f"{name}-cpl.csv", ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"], rows)


def main(out):
    # drawing.py and lists.py own the other files in out/.
    for name in ("ring", "bottom-art-candidate", "top-frame-candidate"):
        shutil.rmtree(out / name, ignore_errors=True)
    with tempfile.TemporaryDirectory(dir=REPO / ".circuit-cache") as temp:
        skip = shutil.ignore_patterns("*.kicad_prl", "fp-info-cache")
        ring, boards = Path(temp) / "ring", Path(temp) / "boards"
        shutil.copytree(R02 / "ring/kicad", ring, ignore=skip)
        shutil.copytree(R02 / "boards", boards, ignore=skip)
        found = {f"{RING}.kicad_sch ERC": rules(f"{RING}.kicad_sch", ring, True),
                 f"{RING}.kicad_pcb DRC + schematic parity": rules(f"{RING}.kicad_pcb", ring, True),
                 f"{PANEL}.kicad_pcb DRC": rules(f"{PANEL}.kicad_pcb", ring, False)}
        gerbers(ring / f"{PANEL}.kicad_pcb", out / "ring/gerber", [*COPPER[:4], "F.Paste", *COPPER[4:]], origin=True)
        for name in ("L12", "L6"):
            placement(ring, out / "ring", name)
        for name in ("bottom-art", "top-frame"):
            found[f"{name}.kicad_pcb DRC"] = rules(f"{name}.kicad_pcb", boards / name, False)
            gerbers(boards / name / f"{name}.kicad_pcb", out / f"{name}-candidate/gerber", COPPER)
        version = cli("version", cwd=REPO).strip()
        (out / "rules.json").write_text(json.dumps({"note": "build_fab.pyが生成。固定版KiCadの全重大度の指摘件数。", "kicad": version, "findings": found}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE / "out")
