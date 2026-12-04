#!/usr/bin/env python3
"""Sync the my-infra runner token into its staging Kubernetes Secret."""

import argparse
import base64
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import urllib.request

CONFIG = Path("/etc/oke-runner-token-sync.json")
SECRET = "github-my-infra-runner"
KUBECTL = ["/usr/bin/kubectl", "--context", "oke-cloud", "-n", "arc-runners",
           "--request-timeout=20s"]
SYNC_ACCOUNT = "system:serviceaccount:arc-runners:github-token-sync"


def run(command, operation, *, env=None, document=None):
    try:
        result = subprocess.run(
            command,
            input=json.dumps(document) if document is not None else None,
            capture_output=True,
            text=True,
            env=env,
            timeout=45,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        raise SystemExit(f"{operation} failed") from None
    return result.stdout


def load_runner_token():
    config = json.loads(CONFIG.read_text())
    home = Path.home()
    words = shlex.split((home / ".config/bws/environment").read_text(), comments=True)
    env = os.environ.copy()
    env["BWS_ACCESS_TOKEN"] = next(
        word.partition("=")[2] for word in words if word.startswith("BWS_ACCESS_TOKEN=")
    )
    item = json.loads(run(
        [str(home / "bin/bws"), "secret", "get", config["item_id"]],
        "Bitwarden item lookup",
        env=env,
    ))
    if (item["id"] != config["item_id"] or item["projectId"] != config["project_id"]
            or item["key"] != "GITHUB_MY_INFRA_RUNNER_PAT" or not item["value"]):
        raise SystemExit("Unexpected Bitwarden item")
    return item["value"]


def sync_runner_token(token, bootstrap=False):
    kubectl = KUBECTL if bootstrap else [*KUBECTL, f"--as={SYNC_ACCOUNT}"]
    get = [*kubectl, "get", "secret", SECRET, "-o", "json"]
    if bootstrap:
        get.append("--ignore-not-found")
    current = run(get, "Kubernetes Secret lookup")
    encoded_token = base64.b64encode(token.encode()).decode()
    secret = json.loads(current) if current else None
    if secret is not None and secret.get("data", {}).get("github_token") == encoded_token:
        print("Runner token is already current")
        return

    request = urllib.request.Request(
        "https://api.github.com/repos/miutaku/my-infra/actions/runners?per_page=1",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20):
            pass
    except (OSError, ValueError):
        raise SystemExit("GitHub did not accept the runner token") from None

    if secret is None:
        run([*kubectl, "create", "-f", "-"], "Kubernetes Secret creation", document={
            "apiVersion": "v1",
            "kind": "Secret",
            "metadata": {"name": SECRET, "namespace": "arc-runners"},
            "type": "Opaque",
            "data": {"github_token": encoded_token},
        })
    else:
        run(
            [*kubectl, "patch", "secret", SECRET, "--type=json", "--patch-file=/dev/stdin"],
            "Kubernetes Secret update",
            document=[
                {"op": "test", "path": "/metadata/resourceVersion",
                 "value": secret["metadata"]["resourceVersion"]},
                {"op": "add", "path": "/data/github_token", "value": encoded_token},
            ],
        )
    print("Runner token synchronized")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bootstrap", action="store_true", help="Allow initial Secret creation")
    args = parser.parse_args()
    try:
        sync_runner_token(load_runner_token(), args.bootstrap)
    except (OSError, ValueError, KeyError, StopIteration) as error:
        sys.exit(f"Runner token synchronization failed ({type(error).__name__})")


if __name__ == "__main__":
    main()
