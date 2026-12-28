"""Inspect the public tree before archiving and the CLI's exact output before upload."""
import hashlib
import json
import re
import sys
from pathlib import Path

DIST = Path("doc/dist")
PUBLIC = {name: digest for digest, name in (
    line.split() for line in Path(__file__).with_name("public.sha256").read_text().splitlines()
)}
# The only .glb files that may ship: exact paths with exact bytes.
MODELS = {
    name: digest for digest, name in (
        line.split() for line in Path(__file__).with_name("models.sha256").read_text().splitlines())
}
WORKER = {
    "name": "zudo-kohaku", "compatibilityDate": "2026-12-12",
    "workersDev": False, "previewUrls": False,
    "assets": {"htmlHandling": "auto-trailing-slash", "notFoundHandling": "404-page"},
}
CONFIG = {"producer": {"name": "cf", "version": "1.4.0"}, "buildContext": {"isPreview": False}}
STATIC = re.compile(
    r"(?:index|404|docs/[^.]+/index)\.html|__zfb/routes\.json|search-index\.json|"
    r"(?:llms(?:-full)?|robots)\.txt|theme-packs/(?:index\.json|graphite/(?:meta\.json|pack\.css))|"
    r"favicon(?:\.ico|\.svg|-(?:16x16|32x32)\.png)|assets/(?:islands-[\w.-]+\.(?:m?js|wasm)|styles-\w+\.css)"
)
BLOCK = re.compile(r"(^|/)(private|files|claude[^/]*|agent-resources|raw|evidence|sources-cache|node_modules)(/|$)", re.I)
PRIVATE = re.compile(rb"libfile_[a-z0-9_-]+|file_[0-9a-f]{32}|\.circuit-cache/|/private/|\.claude/skills/", re.I)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def files(root):
    require(root.is_dir() and not root.is_symlink(), "Invalid output root")
    result = {}
    for item in root.rglob("*"):
        require(not item.is_symlink(), "Symlink in output")
        if item.is_dir():
            continue
        require(item.is_file(), "Non-regular output")
        result[item.relative_to(root).as_posix()] = item.read_bytes()
    return result


def inspect(tree, production):
    required = {"index.html", "404.html", "docs/project/index.html", "docs/components/index.html",
                "docs/verification/index.html", "search-index.json", "__zfb/routes.json"}
    require(all(tree.get(name) for name in required), "Missing site output")
    require(tree["index.html"] != tree["404.html"], "Duplicate error page")
    allowed = {a["path"] for a in json.loads(Path("circuit/publication/assets.json").read_text())["assets"]}
    pages = {r["output"] for r in json.loads(tree["__zfb/routes.json"])["routes"]
             if r["extension"] == "html"}
    require(pages == {name for name in tree if name.endswith(".html")}, "Unlisted or missing HTML")
    downloads = {}
    for name, data in tree.items():
        require(not BLOCK.search(name) and not any(p.startswith(".") for p in name.split("/"))
                and not re.search(r"[%\\?#]", name), "Unsafe output path")
        base = Path(name).name
        if base in PUBLIC:
            require(name == f"r01/{base}" and name in allowed and base not in downloads and hashlib.sha256(data).hexdigest() == PUBLIC[base],
                    "Unapproved R01 bytes, duplicate or path")
            downloads[base] = name
        elif name in MODELS:
            require(name in allowed and hashlib.sha256(data).hexdigest() == MODELS[name], "Unapproved 3D model bytes")
        else:
            require(STATIC.fullmatch(name), f"Unexpected output type: {Path(name).suffix}")
        require(not PRIVATE.search(data), "Private source reference")
        if name.endswith((".json", ".html", ".txt")):
            require(not re.search(rb"/docs/claude(?:[-/]|\b)|/files/", data, re.I), "Raw resource link")
    require(not downloads or downloads.keys() == PUBLIC.keys(), "Incomplete R01 downloads")
    if production:
        require(downloads.keys() == PUBLIC.keys(), "Placeholder build: missing R01 assets")
        require(MODELS.keys() <= tree.keys(), "Missing 3D model")
        selection = json.loads(Path("circuit/publication/selection.json").read_text())
        records = [data for path, data in tree.items() if re.fullmatch("docs/components/records/[^/]+/index.html", path)]
        require(len(records) == len(selection["recordIds"]) >= 4 and selection["sourceIds"],
                "Missing published evidence")
        for code in (b"C5440667", b"C4216", b"C2128", b"C160352"):
            require(any(code in data for data in records), "Missing R01 order code")
    return downloads


def verify_output(tree, output):
    actual = files(output)
    worker = "v1/workers/default/"
    for name, expected in (("v1/config.json", CONFIG), (worker + "worker.config.json", WORKER)):
        require(json.dumps(json.loads(actual.pop(name)), sort_keys=True) == json.dumps(expected, sort_keys=True),
                "Unexpected Cloudflare configuration")
    require(actual == {worker + "assets/" + name: data for name, data in tree.items()},
            "Build Output differs from validated assets or contains extra code")
    print(f"Verified {len(tree)} exact assets, no Worker code or bindings")


if __name__ == "__main__":
    tree = files(DIST)
    inspect(tree, "--production" in sys.argv)
    if "--output" in sys.argv:
        verify_output(tree, Path(sys.argv[sys.argv.index("--output") + 1]))
