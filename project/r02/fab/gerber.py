"""Read the parts of KiCad's Gerber X2 and Excellon files that the R02 checks need. Standard library only."""
import math
import re

POINT = re.compile(r"(?:X(-?\d+)Y(-?\d+))(?:I(-?\d+)J(-?\d+))?D0([123])\*")


def read(text):
    """Return {function, apertures, flashes, strokes, regions}. Coordinates are in mm."""
    if "%MOMM*%" not in text or "%FSLAX46Y46*%" not in text or not text.rstrip().endswith("M02*"):
        raise ValueError("Not a complete KiCad 4.6 mm Gerber file")
    out = {"function": re.search(r"%TF\.FileFunction,([^*]+)\*%", text).group(1), "flashes": [], "strokes": [], "regions": 0,
           "apertures": {int(n): (shape, [float(v) for v in values.split("X")])
                         for n, shape, values in re.findall(r"%ADD(\d+)([A-Za-z]+),([-\dX.]+)\*%", text)}}
    at, aperture, arc, region, tags = (0.0, 0.0), None, False, False, {}
    for line in text.splitlines():
        if m := POINT.fullmatch(line):
            x, y = int(m[1]) / 1e6, int(m[2]) / 1e6
            if m[5] == "3":
                out["flashes"].append({"at": (x, y), "aperture": out["apertures"][aperture], **tags})
            elif m[5] == "1" and not region:
                centre = (at[0] + int(m[3]) / 1e6, at[1] + int(m[4]) / 1e6) if arc and m[3] else None
                out["strokes"].append({"from": at, "to": (x, y), "centre": centre, "width": out["apertures"][aperture][1][0]})
            at = (x, y)
        elif m := re.fullmatch(r"D(\d\d+)\*", line):
            aperture = int(m[1])
        elif line in ("G01*", "G02*", "G03*"):
            arc = line != "G01*"
        elif line == "G36*":
            region = True
            out["regions"] += 1
        elif line == "G37*":
            region = False
        elif m := re.fullmatch(r"%TO\.P,([^,*]+),([^,*]*).*\*%", line):
            tags = {**tags, "ref": m[1], "pad": m[2]}
        elif m := re.fullmatch(r"%TO\.N,([^*]*)\*%", line):
            tags = {**tags, "net": m[1]}
        elif line == "%TD*%":
            tags = {}
    return out


def drills(text):
    """Return a list of (x, y, diameter) in mm."""
    if "METRIC" not in text or "FORMAT={-:-/ absolute / metric / decimal}" not in text or not text.rstrip().endswith("M30"):
        raise ValueError("Not a complete metric Excellon file")
    sizes, tool, hits = {}, None, []
    for line in text.splitlines():
        if m := re.fullmatch(r"T(\d+)C([\d.]+)", line):
            sizes[m[1]] = float(m[2])
        elif m := re.fullmatch(r"T(\d+)", line):
            tool = m[1]
        elif m := re.fullmatch(r"X(-?[\d.]+)Y(-?[\d.]+)", line):
            hits.append((float(m[1]), float(m[2]), sizes[tool]))
    return hits


def turn(point, degrees):
    a = math.radians(degrees)
    return point[0] * math.cos(a) - point[1] * math.sin(a), point[0] * math.sin(a) + point[1] * math.cos(a)
