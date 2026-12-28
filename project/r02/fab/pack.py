"""Build the delivery ZIPs and manifest.json. Standard library only.

Usage: pack.py [output directory]   write manifest.json and the ZIPs (default .circuit-cache/r02-fab)
       pack.py --check              compare the committed files with export.json and manifest.json; CI runs this through check_fab.py

export.json ties the files in out/ to the design files they were made from. Only verify.sh --write renews it, right after a
rebuild with the pinned tools, so pack.py refuses to package an export that is older than the design.
"""
import csv
import hashlib
import io
import json
import posixpath
import re
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
R02 = HERE.parent
REPO = R02.parents[1]
OUT, MECH = HERE / "out", R02 / "mechanics/out"
MANIFEST, EXPORT = HERE / "manifest.json", HERE / "export.json"
BUNDLE = "kohaku-r02-prototype-data.zip"
UPLOADS = {"kohaku-r02-ring-gerber.zip": "ring/gerber", "kohaku-r02-bottom-art-gerber-CANDIDATE.zip": "bottom-art-candidate/gerber",
           "kohaku-r02-top-frame-gerber-CANDIDATE.zip": "top-frame-candidate/gerber"}
# Everything that build_fab.py, drawing.py and lists.py read, relative to the repository.
INPUTS = ["project/r02/contract.json", "project/r02/ring/kicad/**/*", "project/r02/boards/*/*.kicad_*", "project/r02/boards/*.pretty/*",
          "project/r02/mechanics/params.json", "project/r02/mechanics/model.py", "project/r01/r01.json", "circuit/toolchain/*.*",
          *(f"project/r02/fab/{n}" for n in ("build_fab.py", "drawing.py", "lists.py", "gerber.py", "verify.sh", "jlc-library.json", "purchase.json"))]



def digest(data):
    return {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def export_state():
    files = {p for pattern in INPUTS for p in REPO.glob(pattern) if p.is_file() and p.suffix not in (".kicad_prl", ".md") and p.name not in ("fp-info-cache", "smoke.sh")}
    return {"schema": 1, "note": "verify.sh --writeだけが更新する。製造データと、その元になった設計ファイルのSHA-256。",
            "inputs": {p.relative_to(REPO).as_posix(): digest(p.read_bytes())["sha256"] for p in sorted(files)},
            "outputs": {p.relative_to(OUT).as_posix(): digest(p.read_bytes())["sha256"] for p in sorted(OUT.rglob("*")) if p.is_file()}}


def differences(old, new):
    return sorted(n for n in old.keys() | new.keys() if old.get(n) != new.get(n))


def check_export():
    saved, now = json.loads(EXPORT.read_text(encoding="utf-8")), export_state()
    for group in ("inputs", "outputs"):
        if changed := differences(saved[group], now[group]):
            raise ValueError(f"The manufacturing files no longer match their design files ({group}): {', '.join(changed[:6])}. "
                             "Rebuild them with: pnpm cad:fab --write (needs Docker and uv)")


def zipped(entries):
    """Stored, not compressed: the bytes then depend only on the contents and not on the zlib version."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as z:
        for name in sorted(entries):
            info = zipfile.ZipInfo(name, (2026, 12, 29, 0, 0, 0))
            info.create_system, info.external_attr = 3, (0o755 if name.endswith(".sh") else 0o644) << 16
            z.writestr(info, entries[name])
    return buffer.getvalue()


def sources():
    """Committed or staged design files with the exports beside them, so that the checks also run in the unpacked ZIP."""
    paths = ["project/r02", "project/r01/r01.json", "circuit/toolchain"]
    names = subprocess.run(["git", "ls-files", "-z", *paths], cwd=REPO, check=True, capture_output=True, text=True).stdout.split("\0")
    # viewer/ only feeds the website's 3D preview. manifest.json holds the hash of this very ZIP, so it cannot be inside.
    skip = ("project/r02/fab/manifest.json", "project/r02/fab/package-README.md", "project/r02/viewer/")
    return {f"source/{n}": (REPO / n).read_bytes() for n in names if n and not n.startswith(skip)}


def check_links(bundle):
    """Every relative link in a packed document leads to a file or folder of the package."""
    folders = {posixpath.dirname(n)[:k] for n in bundle for k in [m.start() for m in re.finditer("/", n)]}
    for name in (n for n in bundle if n.endswith(".md")):
        for target in re.findall(r"\]\(([^)\s]+)\)", bundle[name].decode()):
            path = target.split("#")[0]
            if path and "://" not in path:
                full = posixpath.normpath(posixpath.join(posixpath.dirname(name), path))
                if full not in bundle and full not in folders:
                    raise ValueError(f"{name} links to {target}, which is not in the package")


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
    bundle["README.md"] = (HERE / "package-README.md").read_bytes()
    bundle |= sources()
    check_links({**bundle, "FILES.csv": b"", "SHA256SUMS": b""})
    listed = io.StringIO()
    csv.writer(listed, lineterminator="\n").writerows([("path", "size", "sha256"), *((n, *digest(d).values()) for n, d in sorted(bundle.items()))])
    bundle["FILES.csv"] = listed.getvalue().encode()
    listing = "".join(f"{hashlib.sha256(d).hexdigest()}  {n}\n" for n, d in sorted(bundle.items()))
    bundle["SHA256SUMS"] = listing.encode()
    zips = {**uploads, BUNDLE: zipped(bundle)}
    manifest = {
        "schema": 1, "revision": "R02", "status": "試作の製造候補。製造承認ではない。発注前の確認が残っている（README.md）。",
        "note": "pack.pyが生成。ZIPはリポジトリに入れず、pack.pyで同じバイト列を作り直せる。",
        "zips": {n: digest(d) for n, d in zips.items()},
        "contentsOf": BUNDLE,
        "contents": {n: digest(d) for n, d in sorted(bundle.items())}}
    return zips, manifest


def main(folder=None, check_only=False):
    check_export()
    zips, manifest = collect()
    saved = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}
    if check_only:
        for group in ("contents", "zips"):
            if changed := differences(saved.get(group, {}), manifest[group]):
                raise ValueError(f"manifest.json is out of date ({group}): {', '.join(changed[:6])}. Run: python3 -B project/r02/fab/pack.py")
        if saved != manifest:
            raise ValueError("manifest.json is out of date. Run: python3 -B project/r02/fab/pack.py")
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
