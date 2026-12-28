"""Mutations of the R02 contract that the offline check must reject."""
import copy
import json
import unittest
from pathlib import Path

import check_r02

CONTRACT = json.loads(Path(__file__).with_name("contract.json").read_text(encoding="utf-8"))


def swap(path, a, b):
    def change(d):
        for key in path:
            d = d[key]
        d[a], d[b] = d[b], d[a]
    return change


def put(path, value):
    def change(d):
        for key in path[:-1]:
            d = d[key]
        d[path[-1]] = value
    return change


MUTATIONS = {
    "LED nets": swap(("circuit", "connections", "D1-D12"), "1", "2"),
    "J1 nets": swap(("circuit", "connections", "J1"), "1", "2"),
    "D13 nets": swap(("circuit", "connections", "D13"), "1", "2"),
    "LED pads": swap(("parts", "LED", "pads"), "1", "2"),
    "D13 pads": swap(("parts", "DIO", "pads"), "1", "2"),
    "LED pad positions": swap(("parts", "LED", "padCentersLocal"), "1", "2"),
    "BT1 colours": swap(("batteryHolder", "polarity"), "red", "black"),
    "screw radius": put(("placement", "screws", "radius"), 60),
    "J1 angle": put(("placement", "j1", "angleDeg"), 150),
    "ring bore": put(("placement", "ring", "insideDiameter"), 116.4),
    "spacer": put(("mechanical", "stackBottomUp", "spacer"), 5.2),
    "fiducial": put(("assembly", "requirements", "fiducialCenterToPanelEdge"), 4.35),
    "moisture": put(("parts", "LED", "moisture"), "MSL 2a-3"),
    "variant": put(("variants", "L6", "dnp"), []),
}


class ContractMutations(unittest.TestCase):
    def test_contract_passes(self):
        check_r02.validate(copy.deepcopy(CONTRACT))

    def test_mutations_fail(self):
        for name, change in MUTATIONS.items():
            with self.subTest(name):
                d = copy.deepcopy(CONTRACT)
                change(d)
                with self.assertRaises(ValueError):
                    check_r02.validate(d)


if __name__ == "__main__":
    unittest.main()
