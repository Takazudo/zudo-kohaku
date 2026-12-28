"""The offline ring check must reject damage made to both saved boards alike."""

import copy
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_ring as c  # noqa: E402

BOARDS = c.load()


def part(board, ref):
    return next(f for f in c.every(board, "footprint") if any(p[1:3] == ["Reference", ref] for p in c.every(f, "property")))


def move(f, dx=0, dy=0, turn=0):
    at = c.one(f, "at")
    x, y, *angle = c.numbers(at)
    at[1:] = [str(x + dx), str(y + dy), str((angle[0] if angle else 0) + turn)]


def outwards(ref, distance):
    def change(board):
        f = part(board, ref)
        x, y = c.numbers(c.one(f, "at"))[:2]
        r = math.dist((x, y), (c.XC, c.YC))
        move(f, (x - c.XC) / r * distance, (y - c.YC) / r * distance)
    return change


def drop(ref, test):
    def change(board):
        f = part(board, ref)
        kept = [x for x in f if not test(x)]
        assert len(kept) < len(f)
        f[:] = kept
    return change


def pads(ref, number, change):
    def run(board):
        for p in c.every(part(board, ref), "pad"):
            if p[1] == number:
                change(p)
    return run


def silk(x):
    return isinstance(x, list) and x[0] in ("fp_line", "fp_text") and c.layers(x) == {"F.SilkS"}


def ring_drawing(layer):
    return lambda b: b.append(["gr_circle", ["center", "150", "100"], ["end", "220", "100"], ["layer", layer]])


def swap_marks(board):
    for t in c.every(board, "gr_text"):
        t[1] = {"1+": "2-", "2-": "1+"}.get(t[1], t[1])


def label_out(board):
    at = c.one(next(t for t in c.every(board, "gr_text") if t[1] == "1+"), "at")
    x, y = c.numbers(at)[:2]
    r = math.dist((x, y), (c.XC, c.YC))
    at[1:3] = [str(x + (x - c.XC) / r * 0.65), str(y + (y - c.YC) / r * 0.65)]


def reverse_net(board):
    nets = [c.one(p, "net") for p in c.every(part(board, "D5"), "pad")]
    nets[0][1], nets[1][1] = nets[1][1], nets[0][1]


DAMAGE = {
    "mask opening under the spacer wall": ring_drawing("F.Mask"),
    "mask opening on the back": ring_drawing("B.Mask"),
    "D13 moved outwards": outwards("D13", 1.4),
    "D13 turned": lambda b: move(part(b, "D13"), turn=180),
    "R2 moved": lambda b: move(part(b, "R2"), dx=1),
    "R7 turned": lambda b: move(part(b, "R7"), turn=180),
    "TP2 moved": outwards("TP2", 1),
    "LED paste removed": pads("D3", "1", lambda p: c.one(p, "layers").remove("F.Paste")),
    "J1 paste removed": pads("J1", "MP", lambda p: c.one(p, "layers").remove("F.Paste")),
    "LED mask margin": pads("D3", "2", lambda p: p.append(["solder_mask_margin", "1"])),
    "LED cathode marks removed": drop("D3", silk),
    "LED cathode letter removed": drop("D3", lambda x: silk(x) and x[0] == "fp_text"),
    "D13 cathode line removed": drop("D13", silk),
    "J1 pin 1 line removed": drop("J1", silk),
    "J1 labels swapped": swap_marks,
    "J1 label under the spacer wall": label_out,
    "LED nets reversed": reverse_net,
    "L6 set changed": lambda b: part(b, "R4").remove(c.one(part(b, "R4"), "variant")),
    "body beyond the wall": lambda b: part(b, "R9").append(
        ["fp_line", ["start", "0", "0"], ["end", "0", "-6"], ["layer", "F.Fab"]]),
    "screw hole moved": lambda b: move(part(b, "H2"), dx=0.1),
}


class RingCheck(unittest.TestCase):
    def test_saved_boards_pass(self):
        c.validate(*BOARDS)

    def test_damage_is_rejected(self):
        for name, change in DAMAGE.items():
            with self.subTest(name):
                boards = copy.deepcopy(BOARDS)
                for board in boards:
                    change(board)
                with self.assertRaises(ValueError) as caught:
                    c.validate(*boards)
                if "-v" in sys.argv:
                    print(f"{name}: {caught.exception}")


if __name__ == "__main__":
    unittest.main()
