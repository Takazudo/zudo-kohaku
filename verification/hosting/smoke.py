"""Production GET checks only. Do not follow redirects to another origin."""
from http.client import HTTPSConnection
from time import sleep
from urllib.parse import quote, urljoin

from inspect_site import DIST, files, inspect, require

HOST = "kohaku.zudolab.dev"


def get(path):
    connection = HTTPSConnection(HOST, timeout=15)
    try:
        connection.request("GET", path, headers={"Cache-Control": "no-cache"})
        response = connection.getresponse()
        return response.status, response.getheader("Location"), response.read()
    finally:
        connection.close()


def verify(tree, downloads):
    for path in ["index.html", "docs/project/index.html", "docs/components/index.html",
                 "docs/verification/index.html", "search-index.json", *downloads.values()]:
        route = "/" + quote(path.removesuffix("index.html"))
        status, _, data = get(route)
        require(status == 200 and data == tree[path], f"Unexpected response for {route}")
    status, location, _ = get("/docs/project")
    require(status in (301, 307, 308) and location and
            urljoin(f"https://{HOST}/docs/project", location) == f"https://{HOST}/docs/project/",
            "Missing canonical slash redirect")
    for route in ["/kohaku-missing-route/", "/docs/claude/", "/files/", "/.claude/", "/private/"]:
        require(get(route)[0] == 404, f"Expected HTTP 404 for {route}")


if __name__ == "__main__":
    tree = files(DIST)
    downloads = inspect(tree, production=True)
    for attempt in range(6):
        try:
            verify(tree, downloads)
            print("Production routes, downloads, slash and HTTP 404 checks passed")
            break
        except (OSError, ValueError):
            if attempt == 5:
                raise
            sleep(10)
