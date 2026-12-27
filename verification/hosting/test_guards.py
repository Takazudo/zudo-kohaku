"""Offline negative controls for validation, output and target identity."""
import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import smoke
from inspect_site import DIST, PUBLIC, files, inspect, verify_output, CONFIG, WORKER


class Guards(unittest.TestCase):
    def test_boundary(self):
        tree = files(DIST)
        inspect(tree, False)
        with self.assertRaises(ValueError):
            inspect({k: v for k, v in tree.items() if Path(k).name not in PUBLIC}, True)
        for name in ["private/demo.html", "docs/claude-skills/index.html", "_headers",
                     "_redirects", "source.zip", "docs/.hidden/index.html", "raw.pdf",
                     "docs/files/index.html", "assets/islands-extra.js.map"]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                inspect({**tree, name: b"test"}, False)
        with self.assertRaises(ValueError):
            inspect({**tree, "index.html": b"/docs/claude-skills/"}, False)
        for name in tree:
            if Path(name).name in PUBLIC:
                with self.assertRaises(ValueError):
                    inspect({**tree, name: b"changed"}, False)

    def test_output(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp)
            worker = output / "v1/workers/default"
            assets = worker / "assets"
            assets.mkdir(parents=True)
            (output / "v1/config.json").write_text(json.dumps(CONFIG))
            config = worker / "worker.config.json"
            config.write_text(json.dumps(WORKER))
            (assets / "index.html").write_bytes(b"test")
            tree = {"index.html": b"test"}
            verify_output(tree, output)
            with self.assertRaises(ValueError):
                verify_output({"index.html": b"changed"}, output)
            for change in [{"bindings": []}, {"workersDev": True}, {"name": "other"}, {"previewUrls": True}]:
                config.write_text(json.dumps({**WORKER, **change}))
                with self.assertRaises(ValueError):
                    verify_output(tree, output)
            config.write_text(json.dumps(WORKER))
            (worker / "index.js").touch()
            with self.assertRaises(ValueError):
                verify_output(tree, output)

    def test_target(self):
        deployment = "11111111-1111-1111-1111-111111111111"
        domain = dict(hostname=smoke.HOST, service="zudo-kohaku", environment="production")
        live = dict(domain, enabled=True, previews_enabled=False)
        results = dict(settings={"bindings": []}, subdomain={"enabled": False, "previews_enabled": False},
                       domains=[live],
                       deployments={"deployments": [{"id": deployment, "versions": [{"percentage": 100}]}]})

        def accepted(**changes):
            data = {k: dict(success=True, result=v) for k, v in {**results, **changes}.items()}
            return subprocess.run(["jq", "-e", "--arg", "expected", deployment, "-f",
                                   Path(__file__).with_name("remote.jq")],
                                  input=json.dumps(data), text=True, stdout=subprocess.PIPE).returncode == 0

        self.assertTrue(accepted())
        self.assertFalse(accepted(domains=[]))
        for invalid in (domain, dict(domain, enabled=True), dict(domain, previews_enabled=False),
                        dict(live, enabled=False), dict(live, previews_enabled=True),
                        dict(live, hostname="other.example"), dict(live, environment="preview")):
            with self.subTest(domain=invalid):
                self.assertFalse(accepted(domains=[invalid]))
        self.assertFalse(accepted(domains=[live, live]))
        self.assertFalse(accepted(subdomain={"enabled": True, "previews_enabled": False}))
        self.assertFalse(accepted(settings={"bindings": [{"type": "kv_namespace"}]}))
        self.assertFalse(accepted(subdomain={"enabled": False, "previews_enabled": True}))
        self.assertFalse(accepted(deployments={"deployments": [{"id": "different", "versions": [{"percentage": 100}]}]}))
        self.assertFalse(accepted(deployments={"deployments": [{"id": deployment, "versions": [{"percentage": 50}]}]}))

    def test_smoke(self):
        tree = files(DIST)

        def get(path, status=308, location="/docs/project/"):
            if path == "/docs/project":
                return status, location, b""
            key = path[1:] + ("index.html" if path.endswith("/") else "")
            return (200, None, tree[key]) if key in tree else (404, None, b"")

        for status in (301, 307, 308):
            with self.subTest(status=status), patch.object(smoke, "get", lambda path: get(path, status)):
                smoke.verify(tree, {})
        for location in (None, "/docs/project", "/docs/components/", "https://other.example/docs/project/"):
            with self.subTest(location=location), patch.object(smoke, "get", lambda path: get(path, 307, location)):
                with self.assertRaisesRegex(ValueError, "canonical slash"):
                    smoke.verify(tree, {})
        # A redirect back from the slash route would form a two-hop loop.
        with patch.object(smoke, "get", lambda path: (307, "/docs/project", b"")
                          if path == "/docs/project/" else get(path, 307)):
            with self.assertRaisesRegex(ValueError, "Unexpected response"):
                smoke.verify(tree, {})
        with patch.object(smoke, "get", lambda path: (200, None, b"") if path == "/files/" else get(path)):
            with self.assertRaises(ValueError):
                smoke.verify(tree, {})


if __name__ == "__main__":
    unittest.main()
