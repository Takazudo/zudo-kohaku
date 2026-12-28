"""Read the parts of KiCad's Gerber X2 and Excellon files that the R02 checks need. Standard library only."""
import math
import re

POINT = re.compile(r"(?:X(-?\d+)Y(-?\d+))(?:I(-?\d+)J(-?\d+))?D0([123])\*")


def read(text):
    """Return {function, apertures, flashes, strokes, regions}. Coordinates are in mm."""
    if "%MOMM*%" not in text or "%FSLAX46Y46*%" not in text or not text.rstrip().endswith("M02*"):
        raise ValueError("Not a complete KiCad 4.6 mm Gerber file")
    out = {"function": re.search(r"%TF\.FileFunction,([^*]+)\*%", text).group(1), "flashes": [], "strokes": [], "regions": [],
           "apertures": {int(n): (shape, [float(v) for v in values.split("X")])
                         for n, shape, values in re.findall(r"%ADD(\d+)([A-Za-z]+),([-\dX.]+)\*%", text)}}
    at, aperture, arc, clockwise, region, tags = (0.0, 0.0), None, False, False, False, {}
    for line in text.splitlines():
        if m := POINT.fullmatch(line):
            x, y = int(m[1]) / 1e6, int(m[2]) / 1e6
            if m[5] == "3":
                out["flashes"].append({"at": (x, y), "aperture": out["apertures"][aperture], **tags})
            elif m[5] == "1" and not region:
                centre = (at[0] + int(m[3]) / 1e6, at[1] + int(m[4]) / 1e6) if arc and m[3] else None
                out["strokes"].append({"from": at, "to": (x, y), "centre": centre, "clockwise": clockwise, "width": out["apertures"][aperture][1][0], **tags})
            elif region:
                if arc:
                    raise ValueError("Arc inside a filled region")
                out["regions"][-1].append((x, y))
            at = (x, y)
        elif m := re.fullmatch(r"D(\d\d+)\*", line):
            aperture = int(m[1])
        elif line in ("G01*", "G02*", "G03*"):
            arc, clockwise = line != "G01*", line == "G02*"
        elif line == "G36*":
            region = True
            out["regions"].append([])
        elif line == "G37*":
            region = False
        elif m := re.fullmatch(r"%TO\.P,([^,*]+),([^,*]*).*\*%", line):
            tags = {**tags, "ref": m[1], "pad": m[2]}
        elif m := re.fullmatch(r"%TO\.N,([^*]*)\*%", line):
            tags = {**tags, "net": m[1]}
        elif m := re.fullmatch(r"%TO\.C,([^*]*)\*%", line):
            tags = {**tags, "part": m[1]}
        elif line == "%TD*%":
            tags = {}
    return out


def middle(stroke):
    """The point halfway along a stroke. An arc with a wrong direction, centre or end has another middle."""
    a, b, c = stroke["from"], stroke["to"], stroke["centre"]
    if c is None:
        return (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    radius = math.dist(a, c)
    if abs(radius - math.dist(b, c)) > 0.002:
        raise ValueError(f"Arc from {a} to {b} is not centred on {c}")
    start, end = (math.atan2(q[1] - c[1], q[0] - c[0]) for q in (a, b))
    sweep = (start - end if stroke["clockwise"] else end - start) % (2 * math.pi) or 2 * math.pi
    half = start + (-sweep if stroke["clockwise"] else sweep) / 2
    return c[0] + radius * math.cos(half), c[1] + radius * math.sin(half)


def area(points):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))) / 2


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
