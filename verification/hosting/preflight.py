"""Manual production diagnostic. Never print response data or exception text."""
import json
import os
import re
import subprocess
from http.client import HTTPSConnection
from pathlib import Path

ENDPOINTS = {
    "settings": "scripts/zudo-kohaku/settings",
    "subdomain": "scripts/zudo-kohaku/subdomain",
    "domains": "domains?service=zudo-kohaku",
    "deployments": "scripts/zudo-kohaku/deployments",
}
LIMIT = 2 * 1024 * 1024


def read_endpoint(account, token, label):
    status = "000"
    try:
        connection = HTTPSConnection("api.cloudflare.com", timeout=20)
        try:
            # http.client never follows redirects. No URL or query comes from dispatch.
            connection.request("GET", f"/client/v4/accounts/{account}/workers/{ENDPOINTS[label]}",
                               headers={"Authorization": f"Bearer {token}"})
            response = connection.getresponse()
            status = response.status
            if status != 200:
                return status, None
            body = response.read(LIMIT + 1)
            if len(body) <= LIMIT:
                data = json.loads(body)
                if (isinstance(data, dict) and data.get("success") is True
                        and not data.get("errors") and data.get("result") is not None):
                    return status, data
        finally:
            connection.close()
    except Exception:
        # Transport and parser exceptions can contain headers or response fragments.
        pass
    return status, None


def diagnose(env):
    account = env.get("CLOUDFLARE_ACCOUNT_ID", "")
    token = env.get("CLOUDFLARE_API_TOKEN", "")
    expected = env.get("EXPECTED_DEPLOYMENT", "")
    if not (env.get("GITHUB_REPOSITORY") == "Takazudo/zudo-kohaku"
            and env.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
            and env.get("GITHUB_REF") == "refs/heads/main"
            and env.get("GITHUB_REF_PROTECTED") == "true"
            and re.fullmatch("[0-9a-f]{32}", account)
            and re.fullmatch(r"[!-~]+", token)
            and re.fullmatch("[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", expected)):
        print("Preflight configuration rejected")
        return False

    results = {}
    for label in ENDPOINTS:
        status, data = read_endpoint(account, token, label)
        print(f"{label} HTTP {status} {'read OK' if data is not None else 'read FAILED'}", flush=True)
        if data is not None:
            results[label] = data
    if len(results) != len(ENDPOINTS):
        return False

    # Apply the unchanged publication policy without exposing data in logs or files.
    check = subprocess.run(
        ["/usr/bin/jq", "-e", "--arg", "expected", expected, "-f", Path(__file__).with_name("remote.jq")],
        input=json.dumps(results).encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        timeout=10, env={},
    )
    return check.returncode == 0


if __name__ == "__main__":
    try:
        passed = diagnose(os.environ)
    except Exception:
        passed = False
    print("Preflight passed" if passed else "Preflight failed")
    raise SystemExit(0 if passed else 1)
