#!/usr/bin/env python3
"""Sync one allowlisted my-infra token into its staging Kubernetes Secret."""

import argparse
import base64
from dataclasses import dataclass
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import urllib.request
from uuid import UUID


@dataclass(frozen=True)
class Destination:
    config: Path
    namespace: str
    secret: str
    key: str
    source_key: str
    service_account: str

    @property
    def kube_command(self):
        return ["/usr/bin/kubectl", "--context", "oke-cloud", "-n", self.namespace,
                "--request-timeout=20s"]

    @property
    def account(self):
        return f"system:serviceaccount:{self.namespace}:{self.service_account}"


RUNNER = Destination(Path("/etc/oke-runner-token-sync.json"), "arc-runners",
                     "github-my-infra-runner", "github_token", "GITHUB_MY_INFRA_RUNNER_PAT",
                     "github-token-sync")
TUNNEL = Destination(Path("/etc/oke-tunnel-token-sync.json"), "cloudflared",
                     "cloudflared-oke-tunnel", "token", "CLOUDFLARE_OKE_TUNNEL_TOKEN",
                     "tunnel-token-sync")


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


def load_token(destination):
    config = json.loads(destination.config.read_text())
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
            or item["key"] != destination.source_key or not item["value"]):
        raise SystemExit("Unexpected Bitwarden item")
    return item["value"]


def validate_token(destination, token):
    if destination == TUNNEL:
        config = json.loads(destination.config.read_text())
        payload = json.loads(base64.b64decode(token, validate=True))
        if (UUID(payload["t"]) != UUID(config["tunnel_id"])
                or not payload["a"] or not payload["s"]):
            raise SystemExit("Unexpected Cloudflare Tunnel token")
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


def sync_token(destination, token, bootstrap=False):
    kube_command = destination.kube_command
    kubectl = kube_command if bootstrap else [*kube_command, f"--as={destination.account}"]
    get = [*kubectl, "get", "secret", destination.secret, "-o", "json"]
    if bootstrap:
        get.append("--ignore-not-found")
    current = run(get, "Kubernetes Secret lookup")
    encoded_token = base64.b64encode(token.encode()).decode()
    secret = json.loads(current) if current else None
    if secret is not None and secret.get("data", {}).get(destination.key) == encoded_token:
        print("Token is already current")
        return

    validate_token(destination, token)

    if secret is None:
        run([*kubectl, "create", "-f", "-"], "Kubernetes Secret creation", document={
            "apiVersion": "v1",
            "kind": "Secret",
            "metadata": {"name": destination.secret, "namespace": destination.namespace},
            "type": "Opaque",
            "data": {destination.key: encoded_token},
        })
    else:
        run(
            [*kubectl, "patch", "secret", destination.secret, "--type=json", "--patch-file=/dev/stdin"],
            "Kubernetes Secret update",
            document=[
                {"op": "test", "path": "/metadata/resourceVersion",
                 "value": secret["metadata"]["resourceVersion"]},
                {"op": "add", "path": f"/data/{destination.key}", "value": encoded_token},
            ],
        )
    print("Token synchronized")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bootstrap", action="store_true", help="Allow initial Secret creation")
    parser.add_argument("--cloudflared", action="store_true", help="Sync the Cloudflare Tunnel token")
    args = parser.parse_args()
    destination = TUNNEL if args.cloudflared else RUNNER
    try:
        sync_token(destination, load_token(destination), args.bootstrap)
    except (OSError, ValueError, KeyError, StopIteration) as error:
        sys.exit(f"Token synchronization failed ({type(error).__name__})")


if __name__ == "__main__":
    main()
