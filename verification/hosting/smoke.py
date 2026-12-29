"""Production GET checks only. Do not follow redirects to another origin."""
import re
from http.client import HTTPSConnection
from pathlib import Path
from time import sleep
from urllib.parse import quote, urljoin

from inspect_site import DIST, files, inspect, require

HOST = "kohaku.zudolab.dev"
MEDIA = {
    ".html": "text/html", ".json": "application/json", ".txt": "text/plain",
    ".csv": "text/csv", ".pdf": "application/pdf", ".png": "image/png",
    ".svg": "image/svg+xml", ".ico": "application/octet-stream", ".css": "text/css",
    ".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm",
    ".glb": "model/gltf-binary",
}

# Pin the observed Insights module and SRI together. Review provider changes
# explicitly. Never fetch the script or log a response containing the site token.
BEACON = re.compile(
    re.escape(
        b'<script type="module" src="https://static.cloudflareinsights.com/beacon.min.js/'
        b'vce701823e78c4301a35b7e07294d87301792088814092" '
        b'integrity="sha512-UKNk8GbxkABxKcXYuLkO16EleLGUkcvJWtpSNmExE0Too3ZaFAxTscNWEc1OdAv5/BikHawapSCaiD2XCmp+Bw==" '
        b'''data-cf-beacon='{"version":"2024.11.0","token":"'''
    )
    + rb"[0-9a-f]{32}"
    + re.escape(b'''","r":1,"spa":2}' crossorigin="anonymous"></script>\n''')
)


def matches(path, mime, expected, actual):
    # No parameters per https://www.iana.org/assignments/media-types/image/vnd.microsoft.icon
    if path == "favicon.ico" and mime.strip(" \t").lower() == "image/vnd.microsoft.icon":
        return actual == expected
    suffix = Path(path).suffix
    media = MEDIA.get(suffix)
    if suffix in (".js", ".mjs"):
        # RFC 9239 §6.1.1 and the legacy application/javascript alias.
        # Check the complete header so a second media type cannot hide after a parameter.
        return actual == expected and re.fullmatch(
            r'(?:text|application)/javascript(?:[ \t]*;[ \t]*charset=(?:utf-8|"utf-8"))?',
            mime.strip(" \t"), re.IGNORECASE | re.ASCII,
        ) is not None
    if not media or mime.partition(";")[0].strip().lower() != media:
        return False
    if actual == expected:
        return True
    if media != "text/html" or expected.count(b"</body>") != 1 or b"data-cf-beacon" in expected:
        return False
    # Compare both sides of the one allowed insertion against the trusted build.
    offset = expected.index(b"</body>")
    end = offset + len(actual) - len(expected)
    return (end > offset and actual[:offset] == expected[:offset] and actual[end:] == expected[offset:]
            and BEACON.fullmatch(actual, offset, end) is not None)


def get(path):
    connection = HTTPSConnection(HOST, timeout=15)
    try:
        connection.request("GET", path, headers={"Cache-Control": "no-cache"})
        response = connection.getresponse()
        mime = response.getheader("Content-Type", "")
        return response.status, response.getheader("Location"), mime, response.read()
    finally:
        connection.close()


def verify(tree):
    for path, expected in sorted(tree.items()):
        if path == "404.html":
            continue
        route = "/" + quote(path.removesuffix("index.html"))
        status, _, mime, data = get(route)
        require(status == 200 and matches(path, mime, expected, data), f"Unexpected response for {route}")
    status, location, _, _ = get("/docs/project")
    require(status in (301, 307, 308) and location and
            urljoin(f"https://{HOST}/docs/project", location) == f"https://{HOST}/docs/project/",
            "Missing canonical slash redirect")
    for route in ["/kohaku-missing-route/", "/docs/claude/", "/files/", "/.claude/", "/private/"]:
        status, _, mime, data = get(route)
        require(status == 404 and matches("404.html", mime, tree["404.html"], data),
                f"Expected built HTTP 404 for {route}")


if __name__ == "__main__":
    tree = files(DIST)
    inspect(tree, production=True)
    for attempt in range(6):
        try:
            verify(tree)
            print("Production routes, downloads, slash and HTTP 404 checks passed")
            break
        except (OSError, ValueError):
            if attempt == 5:
                raise
            sleep(10)
