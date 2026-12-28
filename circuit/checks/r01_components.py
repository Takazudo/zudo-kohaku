"""Offline reconciliation of R01 evidence, proposal, generated pages and built routes."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / ".claude/skills"
PUBLICATION = ROOT / "circuit/publication"
DOCS = Path("doc/src/content/docs")
CSV_HASH = "9c015aabc140762fa406f14a7a766dd012192cac274cfcc4578caeed5b93d1f9"
R01_HASH = "9ff7d476258bf05cb8c0ccd6a1c4717136fffe738f1a8234a65720044c28501b"
CODES = {"C5440667", "C4216", "C2128", "C160352"}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check_source(line, owner):
    code = line["lcsc"]
    facts = load(owner / "facts.json")["facts"]
    orders = [f for f in facts if f["provenance"] == "DISTRIBUTOR-IDENTITY"]
    check(len(orders) == 1 and orders[0]["value"]["variant"] == line["package"],
          f"{code} supplier variant")
    check(any(f["fact_id"].endswith("-cad") and f["verdict"] == "UNSOURCED" for f in facts)
          and any(f["fact_id"].endswith("-pilot") and f["verdict"] == "NEEDS BENCH" for f in facts),
          f"{code} R01 has no CAD verification or measurements")
    [mapping] = load(owner / "pin-map.json")["pin_maps"]
    check(all(p["symbol_pin"].startswith("未割当") and p["footprint_pad"].startswith("未照合")
              for p in mapping["pins"]), f"{code} R01 cannot supply pin or pad assignments")
    return mapping["footprint"]


def check_proposal(project, lines, footprints):
    data = project / "project/r01/r01.json"
    bom = project / "doc/public/r01/kohaku-r01-bom.csv"
    for path, digest in ((data, R01_HASH), (bom, CSV_HASH)):
        check(path.is_file() and not path.is_symlink()
              and hashlib.sha256(path.read_bytes()).hexdigest() == digest, f"R01 drift: {path.name}")
    r01 = load(data)
    with bom.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    article = (project / DOCS / "architecture/bom.mdx").read_text(encoding="utf-8")
    check(len(rows) == 4 and {r["LCSC Part #"] for r in rows} == CODES, "CSV codes")
    for row in rows:
        code = row["LCSC Part #"]
        line, part = lines[code], r01["parts"]["byLcsc"][code]
        refs = row["Designator"].split(",")
        span = refs[0] if len(refs) == 1 else f"{refs[0]}–{refs[-1]}"
        manufacturer, role, mpn = part["supplierListingBrand"], part["roleJa"], part["mpn"]
        check(mpn in row["Comment"] and footprints[code] == row["Footprint"], f"{code} CSV")
        check((line["manufacturer"], line["mpn"], line["function"]) ==
              (manufacturer, mpn, "R01 実装予定。" + role), f"{code} R01 identity or function")
        check([(p["board"], p["refdes"]) for p in line["placements"]] ==
              [(r01["parts"]["board"], ref) for ref in refs], f"{code} declared placements")
        url = r01["references"][code]["url"]
        check(f"| {span} | {mpn} | [{code}]({url}) |" in article
              and f"**{span}**（{manufacturer}）は{role}" in article, f"{code} BOM article")
        sources = load(SKILLS / line["owner_skill"] / "sources.json")["sources"]
        check([s["authoritative_url"] for s in sources if s["authority_class"] == "DISTRIBUTOR_IDENTITY"]
              == [url], f"{code} listing")
    approved = [a["path"] for a in load(PUBLICATION / "assets.json")["assets"]]
    expected = {"favicon.svg"} | {"r01/" + name for name in r01["artifacts"]}
    # R02's 3D previews are the only later additions; the hosting check pins their bytes.
    expected |= {"r02/lamp.glb", "r02/light-path.glb", "r02/ring.glb"}
    check(len(approved) == len(expected) and set(approved) == expected, "Public asset allowlist")
    print("R01 proposal, original BOM, authored BOM, supplier links, footprints and allowlist agree.")


MANUAL_SCOPE = ("Placements declared in the manual inventory remain unverified "
                "against the schematic and the assembled board.")


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.ids = Counter()
        self.words = []
        self.feed(path.read_text(encoding="utf-8"))
        self.close()
        check(all(n == 1 for n in self.ids.values()), f"Duplicate fragment in {path}")

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if values.get("id"):
            self.ids[values["id"]] += 1
        check(not (values.get("href") or "").startswith(("/docs/claude", "/files/")), "Agent URL")

    def handle_data(self, data):
        self.words.append(data)


def check_built(dist, records, rules):
    base = dist / "docs/components"
    urls = Counter(entry["url"] for entry in load(dist / "search-index.json"))
    pages = {p.parent.relative_to(base).as_posix(): Page(p) for p in base.rglob("index.html")}
    expected = {".", "catalog", "records", "integration"}
    manual_pages = {"catalog"}
    for record, line in records.items():
        route = "records/" + record.removeprefix("rec-")
        expected.add(route)
        manual_pages.add(route)
        check(urls[f"/docs/components/{route}/"] == 1, f"{record} trailing-slash search entry")
        check(pages[route].ids[record] == pages["catalog"].ids[record] == 1, f"{record} targets")
        text = " ".join(pages[route].words)
        check(all(line[k] in text for k in ("mpn", "manufacturer", "lcsc", "function")),
              f"{record} built identity")
    check(set(pages) == expected, "Unexpected built component routes")
    for key in manual_pages:
        text = " ".join(" ".join(pages[key].words).split())
        check(MANUAL_SCOPE in text and "as-built design" not in text, f"Manual scope on {key}")
    for key, promise in ((".", "Each record page links to its own owning bundle"),
                         ("catalog", "and to the raw agent resource")):
        check(promise not in " ".join(pages[key].words), f"Disabled resource promise on {key}")
    for rule in rules:
        for target in [rule["rule_id"], *(c["calculation_id"] for c in rule["conditioned_calculations"])]:
            check(pages["integration"].ids[target] == 1, f"{target} missing")


def reconcile(project, dist=None):
    inventory = load(SKILLS / "component-spec-audit/references/inventory.json")
    selection = load(PUBLICATION / "selection.json")
    rules = load(SKILLS / "circuit-spec-integration/references/rules.json")["rules"]
    lines = {line["lcsc"]: line for line in inventory["lines"]}
    check(len(inventory["lines"]) == 4 and lines.keys() == CODES, "R01 planned order codes")
    check([e["refdes"] for e in inventory["exclusions"]] == ["JP1"], "JP1 is copper")
    check(len(rules) == 2 and all(r["verdict"] == "NEEDS BENCH" for r in rules),
          "R01 has no physical results")
    generated = ROOT / DOCS / "components"
    catalog = (generated / "catalog/index.mdx").read_text(encoding="utf-8")
    footprints, records, placements = {}, {}, []
    for code, line in lines.items():
        owner = SKILLS / line["owner_skill"]
        footprints[code] = check_source(line, owner)
        [record] = load(owner / "manifest.json")["records"]
        rid = record["record_id"]
        records[rid] = line
        check(not line["dnp"] and line.get("mounting", "pcb") == "pcb", f"{code} planned assembly")
        refs = [p["refdes"] for p in line["placements"]]
        placements.extend(refs)
        route = "records/" + rid.removeprefix("rec-")
        mdx = (generated / route / "index.mdx").read_text(encoding="utf-8")
        check(f'[{line["mpn"]}](/docs/components/{route}/)' in catalog, f"{code} catalog link")
        heading = f'### {line["mpn"]}\n'
        check(catalog.count(heading) == 1, f"{code} catalog heading")
        entry = catalog.split(heading)[1].split("\n### ", 1)[0]
        for value in (code, rid, line["mpn"], line["manufacturer"], line["function"], line["package"]):
            check(value in mdx and value in entry, f"{code} generated field {value}")
        check(footprints[code] in mdx and "LEDリング " + ", ".join(refs) in entry,
              f"{code} generated footprint or placement")
        check(re.findall(r"^\| LEDリング\s*\| `([A-Z][0-9]+)`", mdx, re.M) == refs,
              f"{code} generated reference designators")
    check(len(placements) == len(set(placements)) == 26, "Expected 26 distinct planned placements")
    check(list(records) == selection["recordIds"], "Published record order")
    print("Four manual R01 records and 26 declared placements agree with generated pages. No CAD binding.")
    check_proposal(project, lines, footprints)
    if dist:
        check_built(dist, records, rules)
        print("Built identities, manual scope, unique targets, search URLs and disabled resource text agree.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=ROOT, help="Checkout containing R01 articles and assets")
    parser.add_argument("--built", action="store_true")
    args = parser.parse_args()
    reconcile(args.project, ROOT / "doc/dist" if args.built else None)
