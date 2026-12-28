"""Offline arithmetic and consistency checks on the R02 design contract, not hardware validation."""
from __future__ import annotations

import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SKILLS = ROOT / ".claude/skills"
DOCS = ROOT / "doc/src/content/docs"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def close(a, b, message, tolerance=0.005):
    check(abs(a - b) <= tolerance, f"{message}: {a} != {b}")


def facts(skill):
    data = json.loads((SKILLS / skill / "facts.json").read_text(encoding="utf-8"))
    return {f["fact_id"]: f["value"] for f in data["facts"]}


def place(local, origin_radius, theta):
    """Footprint-local point to mechanical x, y through the declared KiCad transform."""
    phi = math.radians(270 - theta)
    x, y = local
    bx = -origin_radius * math.cos(math.radians(theta)) + x * math.cos(phi) + y * math.sin(phi)
    by = -origin_radius * math.sin(math.radians(theta)) - x * math.sin(phi) + y * math.cos(phi)
    return -bx, -by


def check_circuit(d):
    c, model = d["circuit"], d["circuit"]["model"]
    for row in c["estimatesMa"]:
        branch = (row["supplyV"] - model["ledV"] - model["d13V"]) * 1000 / model["resistorOhms"]
        close(branch * 12, row["lit12"], "12-LED estimate")
        close(branch * 6, row["lit6"], "6-LED estimate")
    top = c["upperBoundMa"]
    branch = top["supplyV"] * 1000 / (model["resistorOhms"] * (1 - top["resistorTolerance"]))
    close(branch, top["branch"], "Branch bound", 0.0005)
    close(branch * 12, top["lit12"], "Total bound", 0.001)
    everything = {f"{p}{n}" for p in "DR" for n in range(1, 13)} | {"D13", "J1"}
    for name, count in (("L12", 26), ("L6", 14)):
        v = d["variants"][name]
        check(len(v["fitted"]) == len(set(v["fitted"])) == count, f"{name} count")
        check(set(v["fitted"]) | set(v["dnp"]) == everything and not set(v["fitted"]) & set(v["dnp"]),
              f"{name} partition")
        check(all(("D" + r[1:] in v["dnp"]) == (r in v["dnp"])
                  for r in (f"R{n}" for n in range(1, 13))), f"{name} branch halves")


def check_geometry(d):
    led, conn, at, m = d["parts"]["LED"], d["parts"]["CONN"], d["placement"], d["mechanical"]
    face = at["leds"]["emittingFaceRadius"]
    close(face + led["emittingFaceFromPadCenter"], at["leds"]["padCenterRadius"], "LED pad radius")
    for n in range(12):
        theta = at["leds"]["firstDeg"] + n * at["leds"]["pitchDeg"]
        x, y = place((0, -led["emittingFaceFromPadCenter"]), at["leds"]["padCenterRadius"], theta)
        close(math.hypot(x, y), face, "Emitting face radius")
        close(math.degrees(math.atan2(y, x)) % 360, theta % 360, "LED angle")
    inner = at["ring"]["insideDiameter"] / 2
    check(at["leds"]["padCenterRadius"] - led["padSize"][1] / 2 - inner >= 0.3, "LED pad to edge")
    j1 = at["j1"]
    x, y = place(conn["bodyCenterLocal"], j1["footprintOriginRadius"], j1["angleDeg"])
    close(math.hypot(x, y), j1["bodyCenterRadius"], "J1 body radius")
    x, y = place((-1, 0), j1["footprintOriginRadius"], j1["angleDeg"])
    check(math.degrees(math.atan2(y, x)) > j1["angleDeg"], "J1 pad 1 side")
    s = m["stackBottomUp"]
    art_top = s["lid"] + s["batteryRoom"] + s["artBoard"]
    close(art_top + s["spacer"], at["ring"]["bottomZ"], "Ring height")
    guide, acrylic = m["lightGuide"], m["acrylic"]
    axis = s["spacer"] - led["opticalAxisFromBoard"]
    close(axis, guide["opticalAxisAboveArtBoard"], "Axis above art board")
    close(art_top + axis, at["leds"]["opticalAxisZ"], "Axis height")
    bottom = acrylic["bottomZ"] - art_top
    close(bottom + acrylic["thickness"] / 2, guide["acrylicCenterAboveArtBoard"], "Acrylic centre")
    low, high = led["windowHeightFromBoard"]
    margin = min(s["spacer"] - high - bottom, bottom + acrylic["thickness"] - s["spacer"] + low)
    close(margin, guide["windowToAcrylicFaceMin"], "Window margin")
    close(face - acrylic["diameter"] / 2, guide["gapToAcrylic"], "Optical gap")
    close(inner - acrylic["diameter"] / 2, guide["ringToAcrylic"], "Ring gap")
    hole = m["j1Opening"]
    close(at["ring"]["bottomZ"] - conn["body"]["height"], hole["headerEndZ"], "Header end")
    close(at["ring"]["bottomZ"] - conn["matedHeight"], hole["matedEndZ"], "Mated end")
    close(art_top - s["artBoard"] - hole["matedEndZ"], hole["belowArtBoard"], "Plug exposure")
    close(hole["matedEndZ"] - s["lid"], hole["wireSpace"], "Wire space")
    check(hole["tangential"] > conn["body"]["width"] and hole["radial"] > conn["body"]["depth"], "J1 opening")


def check_cost(d):
    cost, parts = d["cost"], d["catalog"]["parts"]
    std, eco = cost["feesUsd"]["standard"], cost["feesUsd"]["economic"]
    check(cost["jointsPerBoard"] == 12 * 2 + 12 * 2 + 2 + 4, "Joint count")
    extended = sum(p["class"] == "Extended" for p in parts.values())
    for lot, row in cost["assemblyUsd"].items():
        n = int(lot)
        check(cost["jointsPerBoard"] * eco["joint"] < std["minPerBoard"], "Per-board minimum applies")
        standard = (std["setup"] + std["stencil"] + std["feederPerPart"] * len(parts)
                    + std["minPerBoard"] * n + std["packing"] + std["confirm"])
        close(standard, row["standard"], f"Standard {lot}")
        close(standard + std["fixture"], row["standardWithFixture"], f"Fixture {lot}")
        close(eco["setup"] + eco["stencil"] + eco["feederPerExtended"] * extended
              + eco["joint"] * cost["jointsPerBoard"] * n + eco["confirm"], row["economic"], f"Economic {lot}")
    close(sum(p["usdEach"] * p["perSet"] for p in parts.values()), cost["partsUsdPerBoard"], "Parts")


def check_evidence(d):
    led, ph = facts("component-r01-xl-4008wwc"), facts("component-r01-b2b-ph-sm4-tb-lf-sn")
    part, conn, bt1 = d["parts"]["LED"], d["parts"]["CONN"], d["batteryHolder"]
    check(led["fact-led-size"] == part["body"], "LED body evidence")
    land = led["fact-led-land"]
    check([land["pad_length"], land["pad_width"]] == part["padSize"], "LED land evidence")
    close((land["gap"] + land["pad_length"]) / 2, part["padCentersLocal"]["1"][0], "LED pad centres")
    reflow = led["fact-led-reflow"]
    check((reflow["peak"], reflow["tolerance"], reflow["max_seconds"]) ==
          tuple(part["reflowC"][k] for k in ("peak", "tolerance", "maxSeconds")), "Reflow evidence")
    check(d["assembly"]["reflowC"]["standard"] == [reflow["peak"], reflow["tolerance"]], "Process temperature")
    check({k: ph["fact-ph-body"][k] for k in conn["body"]} == conn["body"], "J1 body evidence")
    check(ph["fact-ph-mated"] == conn["matedHeight"], "J1 mated evidence")
    size = ph["fact-ph-holder-size"]
    check(all(size[k] == v for k, v in bt1["body"].items()) and size["lead"] == bt1["lead"]["length"],
          "BT1 evidence")
    inventory = json.loads((SKILLS / "component-spec-audit/references/inventory.json").read_text(encoding="utf-8"))
    check({(x["mpn"], x["lcsc"]) for x in inventory["lines"]} ==
          {(p["mpn"], p["lcsc"]) for p in d["parts"].values()}, "Part identities")
    check({p["lcsc"] for p in d["parts"].values()} == set(d["catalog"]["parts"]), "Catalog codes")


def check_articles(d):
    contract = (DOCS / "architecture/r02-contract.mdx").read_text(encoding="utf-8")
    parts = (DOCS / "research/r02-parts.mdx").read_text(encoding="utf-8")
    for row in d["circuit"]["estimatesMa"]:
        check(f"| {row['supplyV']:.1f} | {row['lit12']:.2f} | {row['lit6']:.2f} |" in contract, "Current table")
    for item in d["open"]:
        check(f"| {item['id']} | {item['owner']} | {item['item']} | {item['blocks']} |" in contract, item["id"])
    for code, p in d["catalog"]["parts"].items():
        check(f"| {p['class']} | {p['stock']:,} | {p['usdEach']:.4f} |" in parts and code in parts, code)
    for lot, row in d["cost"]["assemblyUsd"].items():
        check(f"| {lot} | {row['economic']:.2f} | {row['standard']:.2f} | {row['standardWithFixture']:.2f} |"
              in parts, "Cost table")


if __name__ == "__main__":
    data = json.loads((HERE / "contract.json").read_text(encoding="utf-8"))
    for step in (check_circuit, check_geometry, check_cost, check_evidence, check_articles):
        step(data)
    print("R02 contract: circuit, variants, geometry, cost, evidence and articles agree. Physical testing: NOT RUN.")
