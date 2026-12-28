"""Offline negative controls for validation, output and target identity."""
import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import smoke
from inspect_site import DIST, MODELS, PUBLIC, files, inspect, verify_output, CONFIG, WORKER


class Guards(unittest.TestCase):
    def test_boundary(self):
        tree = files(DIST)
        inspect(tree, False)
        with self.assertRaises(ValueError):
            inspect({k: v for k, v in tree.items() if Path(k).name not in PUBLIC}, True)
        for name in ["private/demo.html", "docs/claude-skills/index.html", "_headers",
                     "_redirects", "source.zip", "docs/.hidden/index.html", "raw.pdf",
                     "docs/files/index.html", "assets/islands-extra.js.map",
                     "r02/extra.glb", "ring.glb", "r02/ring.stl"]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                inspect({**tree, name: b"test"}, False)
        with self.assertRaises(ValueError):
            inspect({**tree, "index.html": b"/docs/claude-skills/"}, False)
        for name in tree:
            if Path(name).name in PUBLIC:
                with self.assertRaises(ValueError):
                    inspect({**tree, name: b"changed"}, False)

        for name in MODELS:
            with self.subTest(model=name), self.assertRaises(ValueError):
                inspect({**tree, name: b"changed"}, False)
            with self.subTest(missing=name), self.assertRaisesRegex(ValueError, "Missing 3D model"):
                inspect({k: v for k, v in tree.items() if k != name}, True)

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

    def test_beacon(self):
        token = b"ab" * 16
        beacon = (
            b'<script type="module" src="https://static.cloudflareinsights.com/beacon.min.js/'
            b'vce701823e78c4301a35b7e07294d87301792088814092" '
            b'integrity="sha512-UKNk8GbxkABxKcXYuLkO16EleLGUkcvJWtpSNmExE0Too3ZaFAxTscNWEc1OdAv5/BikHawapSCaiD2XCmp+Bw==" '
            b'''data-cf-beacon='{"version":"2024.11.0","token":"''' + token +
            b'''","r":1,"spa":2}' crossorigin="anonymous"></script>\n'''
        )
        start, end = b"<html><body>approved", b"</body></html>"
        page = start + end
        injected = start + beacon + end

        def accepted(data):
            return smoke.matches("index.html", "text/html", page, data)

        self.assertTrue(accepted(page))
        self.assertTrue(accepted(injected))
        self.assertTrue(smoke.matches("404.html", "text/html", page, injected))
        self.assertFalse(smoke.matches("index.html", "text/plain", page, injected))
        self.assertFalse(smoke.matches("index.html", "application/json", page, page))
        self.assertFalse(smoke.matches("file.csv", "text/html", page, injected))
        self.assertFalse(smoke.matches("file.csv", "text/csv", page, injected))
        self.assertFalse(smoke.matches("file.pdf", "application/pdf", page, injected))
        self.assertFalse(smoke.matches("index.html", "text/html", injected, start + beacon * 2 + end))
        for label, bad in {
            "arbitrary script": start + b"<script>other()</script>" + end,
            "inline body": injected.replace(b"</script>", b"other()</script>"),
            "duplicate": start + beacon * 2 + end,
            "misplaced": beacon + page,
            "extra whitespace": start + beacon + b" " + end,
            "changed prefix": injected.replace(b"approved", b"changed"),
            "changed suffix": injected + b"!",
            "host": injected.replace(b".com/", b".com.example/"),
            "module": injected.replace(b"vce7", b"vce8"),
            "integrity": injected.replace(b"sha512-U", b"sha512-V"),
            "attribute": injected.replace(b"anonymous", b"use-credentials"),
            "extra attribute": injected.replace(b"<script ", b'<script onload="other()" '),
            "config": injected.replace(b'"spa":2', b'"spa":3'),
            "short token": injected.replace(token, token[:-1]),
            "invalid token": injected.replace(token, b"z" * 32),
        }.items():
            with self.subTest(label=label):
                self.assertFalse(accepted(bad))

    def test_smoke(self):
        tree = files(DIST)

        def get(path, status=308, location="/docs/project/"):
            if path == "/docs/project":
                return status, location, "", b""
            key = path[1:] + ("index.html" if path.endswith("/") else "")
            if key in tree:
                return 200, None, smoke.MEDIA[Path(key).suffix], tree[key]
            return 404, None, "text/html", tree["404.html"]

        for status in (301, 307, 308):
            with self.subTest(status=status), patch.object(smoke, "get", lambda path: get(path, status)):
                smoke.verify(tree)
        for location in (None, "/docs/project", "/docs/components/", "https://other.example/docs/project/"):
            with self.subTest(location=location), patch.object(smoke, "get", lambda path: get(path, 307, location)):
                with self.assertRaisesRegex(ValueError, "canonical slash"):
                    smoke.verify(tree)
        for route, response in (
            ("/private/", (404, None, "text/html", b"unexpected content")),
            ("/search-index.json", (200, None, "text/html", tree["search-index.json"])),
            ("/docs/project/", (200, None, "text/html", b"changed page")),
        ):
            with self.subTest(route=route), patch.object(
                smoke, "get", lambda path: response if path == route else get(path)
            ):
                with self.assertRaises(ValueError):
                    smoke.verify(tree)
        # A redirect back from the slash route would form a two-hop loop.
        with patch.object(smoke, "get", lambda path: (307, "/docs/project", "", b"")
                          if path == "/docs/project/" else get(path, 307)):
            with self.assertRaisesRegex(ValueError, "Unexpected response"):
                smoke.verify(tree)
        with patch.object(smoke, "get", lambda path: (200, None, "text/html", tree["404.html"])
                          if path == "/files/" else get(path)):
            with self.assertRaises(ValueError):
                smoke.verify(tree)


if __name__ == "__main__":
    unittest.main()
