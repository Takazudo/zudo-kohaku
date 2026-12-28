"""Clearance arithmetic for the R02 mechanics. Standard library only; prints JSON.

Each entry has the nominal value, the worst case with every tolerance against us, and the root-sum-square case.
"""
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent


def stack(nominal, *tolerances):
    return {"nominal": round(nominal, 3), "worst": round(nominal - sum(tolerances), 3), "rss": round(nominal - math.sqrt(sum(t * t for t in tolerances)), 3)}


def calculate(c, p):
    t, st, led, place = p["tolerances"], c["mechanical"]["stackBottomUp"], c["parts"]["LED"], c["placement"]
    disc, sp, hw = c["mechanical"]["acrylic"], p["spacer"], p["hardware"]
    z, xy, thick = t["printZ"]["value"], t["printXY"]["value"], t["acrylicThickness"]["value"]
    body, solder = t["ledBodyHeight"]["value"], t["solderStandoff"]["value"]
    board = t["boardThicknessPercent"]["value"] / 100
    low, high = led["windowHeightFromBoard"]
    support = sp["support"]["height"]
    out = {}
    # Heights above the bottom art board's upper face.
    out["LEDの発光窓の下端から円板の下面まで"] = stack(st["spacer"] - high - support, z, z, body, solder)
    out["円板の上面からLEDの発光窓の上端まで"] = stack(support + disc["thickness"] - (st["spacer"] - low), z, z, thick, body)
    out["円板の上面から上枠の下面まで"] = stack(st["spacer"] + st["ring"] - support - disc["thickness"], z, z, thick, st["ring"] * board)
    # Radial: six arcs centre the disc; the ring floats on its screw holes.
    loc, disc_minus = sp["locator"], t["acrylicDiameter"]["minus"] / 2
    grow = disc["diameter"] / 2 * t["acrylicExpansionPerK"]["value"] * t["temperatureRiseK"]["value"]
    out["円板と位置決めの半径すき間（最もきつい場合）"] = stack(loc["clearance"], xy, t["acrylicDiameter"]["plus"] / 2, grow)
    count = len(loc["anglesDeg"])
    free = math.radians(max(0, 180 / count - loc["halfAngleDeg"]))
    disc_shift = (loc["clearance"] + xy + disc_minus) / math.cos(free)
    screw = t["screwMajorDiameterMin"]["value"]
    ring_shift = (place["screws"]["hole"] + t["npthHole"]["plus"] - screw) / 2
    spacer_shift = max(0, sp["hole"] + xy - screw) / 2
    bore, bore_tolerance = place["ring"]["insideDiameter"] / 2, t["boardOutline"]["value"] / 2
    out["円板とリング内周のすき間"] = stack(bore - disc["diameter"] / 2, bore_tolerance, disc_shift, ring_shift, spacer_shift)
    out["円板がリング内周に当たったときのLED発光面との残り"] = stack(place["leds"]["emittingFaceRadius"] - bore, bore_tolerance, t["ledPlacement"]["value"], led["body"]["tolerance"] / 2)
    # Battery holder. The ceiling and the rear wall are its datums.
    h, scaled, tol = p["holder"], c["batteryHolder"]["scaledFromDrawing"], c["batteryHolder"]["body"]["tolerance"]
    measured = lambda key, value: h["measured"][key] if h["measured"].get(key) is not None else value
    width, height = measured("bodyWidth", c["batteryHolder"]["body"]["width"]), measured("bodyHeight", c["batteryHolder"]["body"]["height"])
    reading, half = t["scaledReading"]["value"], scaled["leverWidth"] / 2
    off = width / 2 - measured("leverCenterFromWireSideEdge", scaled["leverCenterFromWireSideEdge"])
    shift = h["sideClearance"] + tol / 2
    out["ケース側面のすき間（片側）"] = stack(h["sideClearance"], tol / 2, xy)
    out["つまみのON側に動かせる幅"] = stack(h["leverWindow"]["x"][1] - half - off, shift, reading, xy)
    out["つまみのOFF側の余裕"] = stack(off - half - h["leverWindow"]["x"][0], shift, reading, xy)
    ceiling = st["lid"] + st["batteryRoom"] - p["case"]["ceiling"]
    lever = ceiling - height + measured("leverCenterFromLabelFace", scaled["leverCenterFromLabelFace"])
    tall = scaled["leverHeight"] / 2
    out["つまみの上の余裕"] = stack(h["leverWindow"]["z"][1] - lever - tall, tol, reading, z)
    out["つまみの下の余裕"] = stack(lever - tall - h["leverWindow"]["z"][0], tol, reading, z)
    # A sponge on the lid's front stop keeps the holder against the rear wall.
    out["つまみの先が壁の外面から出る量"] = stack(measured("leverProtrusion", scaled["leverProtrusion"]) - h["endClearance"] - h["leverWall"], reading, xy)
    stop = p["lid"]["holderStop"]
    squash = lambda g: round(100 * (1 - g / stop["foamThickness"]))
    out["電池ケースを背面へ押すスポンジの圧縮率（%）"] = {"nominal": squash(stop["gapAtLongest"] + tol), "min": squash(stop["gapAtLongest"] + 2 * tol + 2 * xy), "max": squash(stop["gapAtLongest"] - 2 * xy)}
    foam = p["lid"]["foam"]
    gap = ceiling - height - st["lid"] - foam["padHeight"]
    squeeze = lambda g: round(100 * (1 - g / foam["thickness"]))
    out["電池ケースを押すスポンジの圧縮率（%）"] = {"nominal": squeeze(gap), "min": squeeze(gap + tol + 2 * z), "max": squeeze(gap - tol - 2 * z)}
    # Screws. Threads bear on the nut's full height when the tip passes it.
    top = sum(st.values())
    stack_tolerance = [board * st[k] for k in ("artBoard", "ring", "topFrame")] + [z, z, t["mainScrewLength"]["value"]]
    short = t["lidScrewLength"]["value"]
    tip = top - hw["mainScrew"]["length"]
    out["上のねじの先端がナットから出る長さ"] = stack(p["case"]["nutSeatZ"] - hw["nut"]["height"] - tip, *stack_tolerance)
    out["上のねじの先端から底ぶたまで"] = stack(tip - st["lid"], *stack_tolerance)
    lid = p["lid"]
    lid_tip = lid["headRecessDepth"] + hw["lidScrew"]["length"]
    out["底ぶたのねじがナットにかかる長さ"] = stack(min(lid_tip, lid["nutSeatZ"] + hw["nut"]["height"]) - lid["nutSeatZ"], z, z, short)
    out["底ぶたのねじの先端から底絵基板まで"] = stack(st["lid"] + st["batteryRoom"] - lid_tip, z, z, short)
    out["底ぶたを外すときのねじの逃げ代"] = stack(lid["washerRecessTopZ"] - lid["padTopZ"] - hw["captiveWasher"]["heightMax"] - (lid_tip - lid["nutSeatZ"]), z, z, z, short)
    return out


if __name__ == "__main__":
    print(json.dumps(calculate(json.loads((HERE.parent / "contract.json").read_text(encoding="utf-8")), json.loads((HERE / "params.json").read_text(encoding="utf-8"))), ensure_ascii=False, indent=2))
