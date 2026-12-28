"""Original Kohaku R02 line art. Standard library only: KiCad's Python and CadQuery's Python both import it.

Coordinates are the contract's mechanical frame: millimetres, seen from above, +x right, +y rear.
Strokes are centre lines with a width. Fills are closed outlines. Nothing here is traced from the R01 image.
"""
import math
from dataclasses import dataclass, field

TAU = 2 * math.pi


@dataclass
class Art:
    strokes: list = field(default_factory=list)  # (width, points, closed)
    fills: list = field(default_factory=list)  # closed outlines

    def line(self, points, width, closed=False):
        self.strokes.append((width, [tuple(p) for p in points], closed))

    def fill(self, points):
        self.fills.append([tuple(p) for p in points])

    def points(self):
        for _, pts, _ in self.strokes:
            yield from pts
        for pts in self.fills:
            yield from pts


def polar(radius, degrees, centre=(0.0, 0.0)):
    a = math.radians(degrees)
    return centre[0] + radius * math.cos(a), centre[1] + radius * math.sin(a)


def arc(radius, start, end, centre=(0.0, 0.0), chord=0.03):
    """Points on an arc; the polyline leaves the true arc by at most `chord`."""
    step = 2 * math.degrees(math.acos(1 - min(chord / radius, 0.5)))
    n = max(2, math.ceil(abs(end - start) / step))
    return [polar(radius, start + (end - start) * i / n, centre) for i in range(n + 1)]


def circle(radius, centre=(0.0, 0.0)):
    return arc(radius, 0, 360, centre)[:-1]


def bezier(p, t):
    u = 1 - t
    c = (u**3, 3 * u * u * t, 3 * u * t * t, t**3)
    return tuple(sum(k * q[i] for k, q in zip(c, p)) for i in (0, 1))


def sample(curve, n=24):
    return [bezier(curve, i / n) for i in range(n + 1)]


class Koi:
    """One fish in its own body coordinates: t runs nose to tail, s runs across from -1 to 1."""

    SPINE = ((-34.5, 14.5), (-39.0, -7.0), (-18.0, -27.0), (8.0, -25.5))
    HALF_WIDTH = ((0, 0.0), (0.02, 2.9), (0.06, 4.7), (0.14, 6.6), (0.24, 7.6), (0.36, 8.3), (0.5, 7.8), (0.66, 6.1), (0.82, 3.9), (0.93, 2.6), (1, 2.3))

    def __init__(self, turn=0.0, patches=()):
        self.cos, self.sin = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        pts = [bezier(self.SPINE, i / 400) for i in range(401)]
        lengths = [0.0]
        for a, b in zip(pts, pts[1:]):
            lengths.append(lengths[-1] + math.dist(a, b))
        self.length, self._lengths = lengths[-1], lengths
        self.patches = patches

    def _u(self, t):
        want = min(max(t, 0), 1) * self.length
        lo, hi = 0, 400
        while hi - lo > 1:
            mid = (lo + hi) // 2
            lo, hi = (mid, hi) if self._lengths[mid] <= want else (lo, mid)
        span = self._lengths[hi] - self._lengths[lo]
        return (lo + (want - self._lengths[lo]) / span) / 400

    def width(self, t):
        """Half width in millimetres, monotone-smoothed between the table's points."""
        table = self.HALF_WIDTH
        t = min(max(t, 0), 1)
        for (t0, w0), (t1, w1) in zip(table, table[1:]):
            if t <= t1:
                k = (t - t0) / (t1 - t0)
                if t0 == 0:
                    return w1 * math.sqrt(k)
                i = table.index((t0, w0))
                m0 = (w1 - table[i - 1][1]) / (t1 - table[i - 1][0])
                m1 = (table[i + 2][1] - w0) / (table[i + 2][0] - t0) if i + 2 < len(table) else (w1 - w0) / (t1 - t0)
                h = t1 - t0
                return (2 * k**3 - 3 * k**2 + 1) * w0 + (k**3 - 2 * k**2 + k) * h * m0 + (3 * k**2 - 2 * k**3) * w1 + (k**3 - k**2) * h * m1

    def raw(self, t, across_mm):
        """Body point at t, `across_mm` from the spine towards the fish's left."""
        u = self._u(t)
        a, b = bezier(self.SPINE, max(u - 1e-3, 0)), bezier(self.SPINE, min(u + 1e-3, 1))
        d = math.dist(a, b)
        tx, ty = (b[0] - a[0]) / d, (b[1] - a[1]) / d
        x, y = bezier(self.SPINE, u)
        extra = (t - min(max(t, 0), 1)) * self.length
        x, y = x + tx * extra + ty * across_mm, y + ty * extra - tx * across_mm
        return x * self.cos - y * self.sin, x * self.sin + y * self.cos

    def at(self, t, s):
        return self.raw(t, s * self.width(t))

    def in_patch(self, t, s):
        return any(((t - t0) / dt) ** 2 + ((s - s0) / ds) ** 2 < 1.12 for t0, s0, dt, ds, _ in self.patches)

    def fin(self, art, root0, root1, tip0, tip1, rays, fine, line):
        """A fan between two edges; each tuple is (t, millimetres across)."""
        r0, r1, p0, p1 = (self.raw(*q) for q in (root0, root1, tip0, tip1))
        rim = []
        for i in range(rays * 4 + 1):
            k = i / (rays * 4)
            bulge = 1 + 0.16 * math.sin(math.pi * k) + (0.035 if i % 4 == 2 else 0)
            mid = tuple((r0[j] + r1[j]) / 2 for j in (0, 1))
            edge = tuple(p0[j] + (p1[j] - p0[j]) * k for j in (0, 1))
            rim.append(tuple(mid[j] + (edge[j] - mid[j]) * bulge for j in (0, 1)))
        art.line([r0, *rim, r1], line)
        for i in range(1, rays):
            k = i / rays
            root = tuple(r0[j] + (r1[j] - r0[j]) * k for j in (0, 1))
            tip = rim[i * 4]
            art.line([tuple(root[j] + (tip[j] - root[j]) * q for j in (0, 1)) for q in (0.12, 0.88)], fine)

    def draw(self, art, line=0.35, fine=0.2):
        n = 90
        outline = [self.at(i / n, 1) for i in range(n + 1)] + [self.at(1 - i / n, -1) for i in range(n + 1)]
        art.line(outline, line)
        for side in (1, -1):
            # Pectoral, pelvic, then the two lobes of the tail.
            self.fin(art, (0.25, side * 7.7), (0.33, side * 8.2), (0.33, side * 18.0), (0.52, side * 14.5), 7, fine, line)
            self.fin(art, (0.62, side * 6.6), (0.67, side * 6.0), (0.71, side * 11.5), (0.80, side * 9.2), 4, fine, line)
            self.fin(art, (1.0, side * 2.3), (1.0, side * 0.15), (1.30, side * 9.5), (1.19, side * 1.6), 5, fine, line)
            eye = self.raw(0.09, side * 3.9)
            art.fill(circle(0.62, eye))
            art.line([self.raw(0.03 - 0.075 * k, side * (1.9 + 3.2 * k + 1.2 * math.sin(3 * k))) for k in (0, 0.2, 0.4, 0.6, 0.8, 1)], fine)
        art.line([self.at(0.205 - 0.035 * (abs(k) / 10) ** 2 * 1.0, k / 10 * 0.96) for k in range(-10, 11)], fine)
        art.line([self.raw(0.36 + 0.36 * k / 20, 1.5 * math.sin(math.pi * k / 20) - 0.6) for k in range(21)], line)
        # Overlapping scales, omitted inside the filled patches so that the patches stay readable.
        pitch, row = 3.3, 0
        t = 0.255
        while t < 0.93:
            half = self.width(t)
            count = int(half // (pitch / 2)) + 1
            for i in range(-count, count + 1):
                across = (i + (row % 2) / 2) * pitch
                if abs(across) > half - 0.7 or self.in_patch(t + 0.01, across / half):
                    continue
                pts = []
                for k in range(-6, 7):
                    a = math.radians(k * 15)
                    q = across + pitch / 2 * math.sin(a)
                    tt = t + 1.75 * math.cos(a) / self.length
                    if abs(q) < self.width(tt) - 0.35 and not self.in_patch(tt, q / self.width(tt)):
                        pts.append(self.raw(tt, q))
                if len(pts) > 4:
                    art.line(pts, fine)
            t += 1.72 / self.length
            row += 1
        for t0, s0, dt, ds, phase in self.patches:
            pts = []
            for i in range(72):
                a = TAU * i / 72
                wobble = 1 + 0.07 * math.sin(3 * a + phase) + 0.05 * math.sin(5 * a + 2 * phase)
                s = s0 + ds * wobble * math.sin(a)
                pts.append(self.at(t0 + dt * wobble * math.cos(a), min(max(s, -0.86), 0.86)))
            art.fill(pts)


def koi_pair():
    """The acrylic engraving, seen from above."""
    art = Art()
    Koi(0, ((0.125, 0.0, 0.05, 0.36, 0.4), (0.37, 0.15, 0.085, 0.70, 1.1), (0.70, -0.1, 0.07, 0.72, 2.2))).draw(art)
    Koi(180, ((0.12, 0.05, 0.06, 0.38, 2.0), (0.46, -0.2, 0.10, 0.62, 0.2), (0.78, 0.1, 0.055, 0.75, 1.4))).draw(art)
    return art


def lily(art, centre, radius, notch, line):
    """A lily pad with one notch and radial veins."""
    art.line([centre, *arc(radius, notch + 14, notch + 346, centre), centre], line, closed=True)
    for i in range(1, 12):
        a = notch + 14 + 332 * i / 12
        art.line([polar(max(radius * 0.24, 1.6), a, centre), polar(min(radius * 0.86, radius - 0.8), a, centre)], line)


def water():
    """Exposed gold on the bottom art board, inside the visible radius."""
    art, line = Art(), 0.25
    pads = [((-19.5, 38.5), 6.2, 250), ((-8.9, 42.6), 3.2, 100), ((19.5, -38.5), 6.2, 70), ((8.9, -42.6), 3.2, 280)]
    # Long broken ripples around the pond.
    for i, radius in enumerate((36, 39, 42, 45, 48)):
        for start in (0, 180):
            for a0, a1 in ((start + 4 + 7 * (i % 3), start + 62 + 9 * (i % 2)), (start + 70 + 9 * (i % 2), start + 172 + 7 * (i % 3))):
                run = []
                for p in arc(radius, a0, a1):
                    if any(math.dist(p, c) < r + 1.1 for c, r, _ in pads):
                        if len(run) > 3:
                            art.line(run, line)
                        run = []
                    else:
                        run.append(p)
                if len(run) > 3:
                    art.line(run, line)
    art.line(circle(50.6), 0.4, closed=True)
    # A small ripple in the still water between the fish.
    for radius in (3.0, 5.2, 7.6, 10.2):
        for start in (20, 200):
            art.line(arc(radius, start, start + 140), line)
    for centre, radius, notch in pads:
        lily(art, centre, radius, notch, 0.3)
    return art


# Strokes on a 4 x 6 grid, drawn for this project so that no font is redistributed.
GLYPHS = {
    "K": [[(0, 0), (0, 6)], [(4, 6), (0, 2.6)], [(1.3, 3.7), (4, 0)]],
    "O": [[(2 + 2.1 * math.cos(TAU * i / 32), 3 + 3 * math.sin(TAU * i / 32)) for i in range(33)]],
    "H": [[(0, 0), (0, 6)], [(4, 0), (4, 6)], [(0, 3), (4, 3)]],
    "A": [[(0, 0), (2, 6), (4, 0)], [(0.75, 2.2), (3.25, 2.2)]],
    "U": [[(0, 6), (0, 2), *[(2 - 2 * math.cos(math.pi * i / 12), 2 - 2 * math.sin(math.pi * i / 12)) for i in range(1, 12)], (4, 2), (4, 6)]],
}


def curved_word(art, word, radius, height, advance, width):
    """Lettering at the front, upright for a reader standing in front of the lamp."""
    scale = height / 6
    for i, letter in enumerate(word):
        mid = (i - (len(word) - 1) / 2) * advance
        for stroke in GLYPHS[letter]:
            pts = []
            for x, y in stroke:
                along = mid + (x - 2) * scale
                pts.append(polar(radius - (y - 3) * scale, 270 + math.degrees(along / radius)))
            art.line(pts, width)


def frame(screw_radius, screw_angles, led_angles, inner, outer):
    """Exposed gold on the top frame."""
    art = Art()
    art.line(circle(inner + 0.9), 0.4, closed=True)
    art.line(circle(outer - 0.9), 0.4, closed=True)
    art.line(circle(outer - 1.8), 0.25, closed=True)
    art.line(circle(inner + 5.2), 0.25, closed=True)
    for i in range(120):
        a = i * 3
        art.line([polar(inner + (1.9 if a % 15 == 0 else 3.1), a), polar(inner + 4.2, a)], 0.4 if a % 15 == 0 else 0.25)
    for a in screw_angles:
        art.line(circle(3.55, polar(screw_radius, a)), 0.3, closed=True)
    for a in led_angles:
        if abs((a - 270 + 180) % 360 - 180) > 20:
            art.line(arc(screw_radius, a - 6, a + 6), 0.35)
    for a in (30, 90, 150, 210, 330):
        x, y = polar(screw_radius, a)
        art.fill([polar(1.0 if k % 2 == 0 else 0.42, a + 45 * k, (x, y)) for k in range(8)])
    curved_word(art, "KOHAKU", screw_radius, 3.4, 5.2, 0.4)
    return art


def svg(art, radius, extra="", background="#101417", colour="#f4ecd2"):
    """A preview or exchange drawing in millimetres; y is flipped for SVG."""
    size = 2 * radius
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{size:g}mm" height="{size:g}mm" viewBox="{-radius:g} {-radius:g} {size:g} {size:g}">']
    if background:
        out.append(f'<circle r="{radius:g}" fill="{background}"/>')
    out.append(extra)
    out.append(f'<g id="fill" fill="{colour}">')
    out += ['<path d="M' + " L".join(f"{x:.3f},{-y:.3f}" for x, y in pts) + ' Z"/>' for pts in art.fills]
    out.append(f'</g><g id="line" fill="none" stroke="{colour}" stroke-linecap="round" stroke-linejoin="round">')
    out += [f'<path stroke-width="{w:g}" d="M' + " L".join(f"{x:.3f},{-y:.3f}" for x, y in pts) + (" Z" if closed else "") + '"/>' for w, pts, closed in art.strokes]
    out.append("</g></svg>\n")
    return "\n".join(filter(None, out))
