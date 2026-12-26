"""Offline consistency checks on the Kohaku R01 proposal, not hardware validation."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from decimal import Decimal as D
from pathlib import Path
from urllib.parse import urlsplit


def check(ok, message):
    if not ok:
        raise ValueError(message)


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def check_articles(d):
    """Compare published tables and citations to the frozen numerical source."""
    docs = ROOT / "doc/src/content/docs"
    articles = {p.relative_to(docs).as_posix(): p.read_text(encoding="utf-8")
                for section in ("project", "architecture", "research", "decisions", "verification")
                for p in (docs / section).glob("*.mdx")}
    body = "\n".join(articles.values())
    for key, source in d["references"].items():
        check(source["url"] in body, "Missing article citation: " + key)
    for name, spec in d["artifacts"].items():
        url = f"(/r01/{name})"
        if name.endswith(".png"):
            url = f"![{spec['altJa']}]" + url
        check(url in body, "Missing figure or download: " + name)
    for code, part in d["parts"]["byLcsc"].items():
        row = (f"| {part['mpn']} | [{code}]({d['references'][code]['url']}) | "
               f"{part['assemblyClassR01']} | {part['usdEachAtFiveUnits']} |")
        check(row in articles["architecture/bom.mdx"], "BOM article drift: " + code)
    for sample in d["electrical"]["model"]["estimatesOnly"]:
        row = f"| {sample['v']:.1f} | {sample['mA']:.2f} |"
        check(row in articles["architecture/overview.mdx"], "Current table drift")
    five, twenty = d["cost"]["perUnitUsd"]
    for key in ("parts", "assembly", "ringPcb", "assembledRing",
                "twoDecorativePcbs", "threeBoardsWithPcba"):
        check(f"| {five[key]} | {twenty[key]} |" in articles["research/cost.mdx"],
              "Estimate table drift: " + key)
    print("Articles: R01 citations, figures, downloads, BOM, current and cost tables present.")


def validate(data, assets):
    check(assets.is_dir() and not assets.is_symlink(), "Expected regular R01 directory")
    d = json.loads(data.read_text(encoding="utf-8"), parse_float=D)
    check(d["revision"] == "R01" and d["project"] == "Kohaku", "Wrong project/revision")
    check(set(d["artifacts"]) == {"kohaku-r01.pdf", "kohaku-r01-bom.csv", "concept.png",
          "plan.png", "circuit.png", "light-guide.png", "connector.png"}, "Unexpected asset set")
    check({f.name for f in assets.iterdir()} == set(d["artifacts"]), "Unexpected R01 contents")
    for filename, spec in d["artifacts"].items():
        path = assets / filename
        check(path.is_file() and not path.is_symlink(), "Missing regular file: " + filename)
        payload = path.read_bytes()
        check(len(payload) == spec["bytes"] and hashlib.sha256(payload).hexdigest() == spec["sha256"],
              "Asset drift: " + filename)
    check(d["artifacts"]["kohaku-r01.pdf"]["sha256"] ==
          "337f5c9aee4a75c683c421293ca75ae20cdf81c50db03ba1293526f415ca268d", "Use the public PDF, never the contact sheet master")
    check(d["artifacts"]["kohaku-r01-bom.csv"]["sha256"] ==
          "9c015aabc140762fa406f14a7a766dd012192cac274cfcc4578caeed5b93d1f9",
          "Original CSV changed")
    check(len({s["url"] for s in d["references"].values()}) == 16 == len(d["references"]), "Source set differs from R01")
    for source in d["references"].values():
        url = urlsplit(source["url"])
        check(url.scheme == "https" and url.hostname and not url.username, "Invalid source URL")
        check(source["pdfPages"] and set(source["pdfPages"]) <= {1, 2, 3, 4}, "Page reference")
    print("Public assets: PDF, CSV, 5 figures. Source links: 16 unique URLs (offline check).")
    parts = d["parts"]
    check(parts["csv"] == "kohaku-r01-bom.csv", "Unexpected BOM filename")
    with (assets / parts["csv"]).open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    ids = {"C5440667":("XL-4008WWC",["D"+str(i) for i in range(1,13)]),
           "C4216":("0603WAF3302T5E",["R"+str(i) for i in range(1,13)]),
           "C2128":("1N4148WS",["D13"]), "C160352":("B2B-PH-SM4-TB(LF)(SN)",["J1"])}
    check(len(rows) == 4 and set(ids) == set(parts["byLcsc"]), "Board orderable identities")
    all_refs = []
    cost = D(0)
    for row in rows:
        code = row["LCSC Part #"]
        spec = parts["byLcsc"][code]
        refs = row["Designator"].split(",")
        check((spec["mpn"], refs) == ids[code] and spec["mpn"] in row["Comment"], code)
        check(row["Footprint"].strip(), "Empty footprint label")
        check(spec["source"] == code and d["references"][code]["url"].endswith("/"+code),
              "Incorrect part link: " + code)
        all_refs += refs
        cost += len(refs) * D(spec["usdEachAtFiveUnits"])
    check(len(all_refs) == len(set(all_refs)) == 26, "Duplicate/missing designators")
    check([(v["ref"],v["quantity"]) for v in parts["offBoard"]] == [("BT1",1),("CELL",2)],
          "Off-board items")
    check(parts["offBoard"][0]["mpn"] == "CH01-2032-ASTH150MM" and
          parts["offBoard"][1]["type"] == "CR2032" and parts["offBoard"][1]["series"], "Power")
    check([f["ref"] for f in parts["nonBomFeatures"]] == ["JP1"], "JP1 is a PCB feature")
    print("BOM: 4 order codes, 26 distinct SMT placements. BT1 and 2 cells separate. JP1 copper.")
    e = d["electrical"]
    fit = e["model"]
    check(e["groups"] == {"direct":[1,3,5,7,9,11], "viaJP1":[2,4,6,8,10,12]}, "Branch assignment")
    check(e["parallelBranches"] == 12 and fit["resistorOhms"] == 33000 and
          e["nominalV"] == 6 and e["assembledFaces"] == 1 and
          e["resistorsPerBranch"] == e["ledsPerBranch"] == 1, "Topology")
    check([r["v"] for r in fit["estimatesOnly"]] == [6,D("5.6"),D("4.8")], "Voltage cases")
    for sample in fit["estimatesOnly"]:
        ma = (sample["v"] - fit["ledAssumedV"] - fit["d13AssumedV"]) * 12000 / fit["resistorOhms"]
        check(ma.quantize(D("0.01")) == sample["mA"], "Current estimate")
    m = d["mechanical"]
    acrylic = m["acrylic"]
    check(m["outsideDiameter"] == 142 and acrylic["diameter"] == D("115.2"), "Dimensions")
    check(sum(l["thickness"] for l in m["stackBottomUp"]) == m["bodyHeight"] == D("23.8"),
          "Stack height")
    check(m["bodyHeight"] + m["feetHeight"] == m["upperFaceHeightWithFeet"] == D("25.8"),
          "Height incl. feet")
    check(acrylic["top"] - acrylic["bottom"] == acrylic["thickness"] == 3, "Plate thickness")
    check((acrylic["bottom"] + acrylic["top"])/2 == m["leds"]["opticalAxisHeightAssumed"],
          "Light guide alignment")
    check(m["leds"]["emittingFaceRadius"] - acrylic["diameter"]/2 ==
          m["leds"]["gapToAcrylic"] == D("0.9"), "Optical gap")
    for name in ["leds","screws"]:
        check(m[name]["count"] * m[name]["pitchDeg"] == 360, "Polar pattern: " + name)
    check(m["leds"]["firstDeg"] - m["screws"]["firstDeg"] == 15, "Angular offset")
    print("R01 arithmetic: 3 current estimates, stack, gap and angles consistent.")
    prices = d["cost"]["perUnitUsd"]
    check([p["lot"] for p in prices] == [5,20], "Estimate lots")
    check(cost.quantize(D("0.01")) == D(prices[0]["parts"]), "5-unit parts subtotal")
    for p in prices:
        check(sum(D(p[k]) for k in ("parts","assembly","ringPcb")) == D(p["assembledRing"]),
              "Ring subtotal")
        check(D(p["assembledRing"]) + D(p["twoDecorativePcbs"]) == D(p["threeBoardsWithPcba"]),
              "Board subtotal")
    t = d["verification"]
    check(t["state"] == "NOT RUN" and t["measurements"] == [], "R01 has no measured results")
    check(t["elapsedHours"] == [0,1,8,24,50,100] and t["litCounts"] == [12,6] and
          t["supplyV"] == [D("6.4"),6,D("5.6"),D("4.8")], "Bench plan")
    # Pin the complete proposal, including source locators, unrounded prices and figure digests.
    check(hashlib.sha256(data.read_bytes()).hexdigest() ==
          "9ff7d476258bf05cb8c0ccd6a1c4717136fffe738f1a8234a65720044c28501b",
          "R01 snapshot drift: retain the original and version changes separately")
    check_articles(d)
    print("Estimates: 5 and 20 units reconcile. Physical testing: NOT RUN.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=HERE / "r01.json")
    parser.add_argument("--assets", type=Path, default=ROOT / "doc/public/r01")
    a = parser.parse_args()
    validate(a.data, a.assets)
