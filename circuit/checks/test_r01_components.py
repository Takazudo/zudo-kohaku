"""Negative controls use synthetic pages and in-memory mutations only."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import r01_components as r01


class ComponentChecks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dist = Path(tmp.name)
        self.root = self.dist / "docs/components"
        self.records = {"rec-test": dict(mpn="Part", manufacturer="Vendor", lcsc="Code", function="Role")}
        self.rules = [dict(rule_id="rule-a", conditioned_calculations=[dict(calculation_id="calc-a")])]
        for route, html in {
            ".": "Landing",
            "catalog": '<span id="rec-test"></span>' + r01.MANUAL_SCOPE,
            "records": "Index",
            "records/test": "<article id=rec-test>Vendor Part Code Role</article>" + r01.MANUAL_SCOPE,
            "integration": "<h2 id=rule-a>Rule</h2><span id=calc-a></span>",
        }.items():
            (self.root / route).mkdir(parents=True, exist_ok=True)
            (self.root / route / "index.html").write_text(html, encoding="utf-8")
        self.search = self.dist / "search-index.json"
        self.search.write_text(json.dumps([dict(url="/docs/components/records/test/")]))
        r01.check_built(self.dist, self.records, self.rules)

    def test_manual_scope(self):
        for route in ("catalog", "records/test"):
            path = self.root / route / "index.html"
            content = path.read_text()
            path.write_text(content.replace(r01.MANUAL_SCOPE, "Fitted in the as-built design."))
            with self.assertRaisesRegex(ValueError, "Manual scope"):
                r01.check_built(self.dist, self.records, self.rules)
            path.write_text(content)

    def test_duplicate_fragments(self):
        with (self.root / "integration/index.html").open("a") as f:
            f.write('<span id="rule-a"></span>')
        with self.assertRaisesRegex(ValueError, "Duplicate fragment"):
            r01.check_built(self.dist, self.records, self.rules)

    def test_disabled_promises(self):
        for file, text in (("index.html", "Each record page links to its own owning bundle"),
                           ("catalog/index.html", "and to the raw agent resource")):
            path = self.root / file
            content = path.read_text()
            path.write_text(content + text)
            with self.assertRaisesRegex(ValueError, "Disabled resource promise"):
                r01.check_built(self.dist, self.records, self.rules)
            path.write_text(content)

    def test_search_near_misses(self):
        for url in ("/other/records/test/", "/docs/components/records/test",
                    "/docs/components/records/test//", "/docs/components/records/test2/"):
            self.search.write_text(json.dumps([dict(url=url)]))
            with self.assertRaisesRegex(ValueError, "search entry"):
                r01.check_built(self.dist, self.records, self.rules)

    def test_inventory_drift(self):
        load = r01.load
        inventory = load(r01.SKILLS / "component-spec-audit/references/inventory.json")
        for key, value in (("mpn", "wrong suffix"), ("manufacturer", "other vendor"),
                           ("function", "unknown"), ("placements", [])):
            with self.subTest(key=key):
                def changed(path):
                    data = load(path)
                    if path.name == "inventory.json":
                        data["lines"][0][key] = value
                    return data

                with patch.object(r01, "load", side_effect=changed), self.assertRaisesRegex(
                        ValueError, inventory["lines"][0]["lcsc"]):
                    r01.reconcile(r01.ROOT)


if __name__ == "__main__":
    unittest.main()
