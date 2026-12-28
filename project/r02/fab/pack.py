"""Build the delivery ZIPs and manifest.json. Standard library only.

Usage: pack.py [output directory]   write manifest.json and the ZIPs (default .circuit-cache/r02-fab)
       pack.py --check              compare the committed files with manifest.json; CI runs this through check_fab.py
"""
import hashlib
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
R02 = HERE.parent
REPO = R02.parents[1]
OUT, MECH = HERE / "out", R02 / "mechanics/out"
MANIFEST = HERE / "manifest.json"
BUNDLE = "kohaku-r02-prototype-data.zip"
UPLOADS = {"kohaku-r02-ring-gerber.zip": "ring/gerber", "kohaku-r02-bottom-art-gerber-CANDIDATE.zip": "bottom-art-candidate/gerber",
           "kohaku-r02-top-frame-gerber-CANDIDATE.zip": "top-frame-candidate/gerber"}
# Saved design files that the exports are made from. A change here without a new export must fail the check.
INPUTS = ["ring/kicad/*.kicad_*", "ring/kicad/*.pretty/*", "boards/*/*.kicad_*", "boards/*.pretty/*", "fab/jlc-library.json", "fab/purchase.json"]


def digest(data):
    return {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def zipped(entries):
    """Stored, not compressed: the bytes then depend only on the contents and not on the zlib version."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as z:
        for name in sorted(entries):
            info = zipfile.ZipInfo(name, (2026, 12, 29, 0, 0, 0))
            info.create_system, info.external_attr = 3, 0o644 << 16
            z.writestr(info, entries[name])
    return buffer.getvalue()


def sources():
    """Committed or staged design files, so that local leftovers never reach the package."""
    names = subprocess.run(["git", "ls-files", "-z", "project/r02", "circuit/toolchain"], cwd=REPO, check=True, capture_output=True, text=True).stdout.split("\0")
    # viewer/ only feeds the website's 3D preview; fab/out and mechanics/out are packed in the numbered folders.
    skip = ("project/r02/fab/out/", "project/r02/fab/manifest.json", "project/r02/mechanics/out/", "project/r02/viewer/")
    return {f"source/{n}": (REPO / n).read_bytes() for n in names if n and not n.startswith(skip)}


def collect():
    files = {p.relative_to(OUT).as_posix(): p.read_bytes() for p in OUT.rglob("*") if p.is_file()}
    uploads = {name: zipped({Path(n).name: data for n, data in files.items() if n.startswith(folder + "/")}) for name, folder in UPLOADS.items()}
    bundle = {f"1-ring-pcba/{Path(n).name}": d for n, d in files.items() if n.startswith("ring/L")}
    bundle |= {("1-ring-pcba/" if "ring" in n else "2-decorative-boards-CANDIDATE/") + n: d for n, d in uploads.items()}
    for path in sorted(MECH.iterdir()):
        folder = {"acrylic": "3-acrylic-CANDIDATE", "case": "4-printed-parts", "lid": "4-printed-parts", "spacer": "4-printed-parts",
                  "bottom": "2-decorative-boards-CANDIDATE", "top": "2-decorative-boards-CANDIDATE"}.get(path.stem.split("-")[0], "5-assembly")
        bundle[f"{folder}/{path.name}"] = path.read_bytes()
    bundle |= {f"5-assembly/{Path(n).name}": d for n, d in files.items() if n.startswith("assembly/")}
    bundle |= {f"5-assembly/{n}": files[n] for n in ("parts-list.csv", "cost.csv", "rules.json")}
    bundle["README.md"] = (HERE / "README.md").read_bytes()
    bundle |= sources()
    listing = "".join(f"{hashlib.sha256(d).hexdigest()}  {n}\n" for n, d in sorted(bundle.items()))
    bundle["SHA256SUMS"] = listing.encode()
    zips = {**uploads, BUNDLE: zipped(bundle)}
    inputs = sorted({p for pattern in INPUTS for p in R02.glob(pattern) if p.is_file() and p.suffix != ".kicad_prl"})
    manifest = {
        "schema": 1, "revision": "R02", "status": "試作の製造候補。製造承認ではない。発注前の確認が残っている（README.md）。",
        "note": "pack.pyが生成。ZIPはリポジトリに入れず、pack.pyで同じバイト列を作り直せる。",
        "zips": {n: digest(d) for n, d in zips.items()},
        "inputs": {p.relative_to(R02).as_posix(): digest(p.read_bytes())["sha256"] for p in inputs},
        "contents": {n: digest(d) for n, d in sorted(bundle.items()) if not n.startswith("source/")},
        "sourceFiles": sum(n.startswith("source/") for n in bundle)}
    return zips, manifest


def main(folder=None, check_only=False):
    zips, manifest = collect()
    saved = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}
    if check_only:
        for group in ("inputs", "contents", "zips"):
            a, b = saved.get(group, {}), manifest[group]
            changed = sorted(n for n in a.keys() | b.keys() if a.get(n) != b.get(n))
            if changed:
                remedy = "run pnpm cad:fab --write (needs Docker)" if group == "inputs" else "run python3 -B project/r02/fab/pack.py"
                raise ValueError(f"manifest.json is out of date ({group}): {', '.join(changed[:6])}. If the change is intended, {remedy}.")
        if saved != manifest:
            raise ValueError("manifest.json is out of date; run python3 -B project/r02/fab/pack.py")
        return
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in zips.items():
        (folder / name).write_bytes(data)
        print(f"{hashlib.sha256(data).hexdigest()}  {len(data):>9}  {folder / name}")


if __name__ == "__main__":
    if "--check" in sys.argv:
        main(check_only=True)
    else:
        main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else REPO / ".circuit-cache/r02-fab")
