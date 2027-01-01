#!/usr/bin/env python3
"""Configure the watch groups that control IPv4 VRRP."""

from ipaddress import IPv4Address
import json
import os
from pathlib import Path
import re
import sys
from time import sleep

sys.path.insert(0, str(Path.cwd() / "scripts" / "lib"))
from ix_connect import connect, emit, get_running_config


def default_next_hop(routing_table, interface):
    route = re.search(
        rf"(?m)^.*?\b0\.0\.0\.0/0 [^\r\n]*?\bvia ([0-9.]+), {re.escape(interface)}(?:,|$)",
        routing_table,
    )
    return str(IPv4Address(route[1])) if route else None


def configuration_changes(running, monitors):
    commands = []
    globals_ = set(running.splitlines())
    for monitor in monitors:
        name = monitor["name"]
        header = f"watch-group {name} 10"
        event = f'event 10 ip unreach-host {monitor["host"]} {monitor["interface"]}'
        if "next_hop" in monitor:
            event += f' {monitor["next_hop"]}'
        if "decrement" in monitor:
            actions = [
                f'action {seq} ip decrement-vrrp-priority {vrid} {monitor["decrement"]}'
                for seq, vrid in enumerate(monitor["vrids"], 10)
            ]
        else:
            actions = [
                f"action {seq} ip shutdown-vrrp {vrid}"
                for seq, vrid in enumerate(monitor["vrids"], 10)
            ]
        settings = ["probe-counter variance 3", "probe-counter restorer 3", event, *actions]
        enable = f"network-monitor {name} enable"
        block = re.search(rf"(?m)^{re.escape(header)}\r?\n((?:[ \t]+[^\n]*\n)*)", running)
        if block is None or {line.strip() for line in block[1].splitlines()} != set(settings):
            if block is not None:
                if enable in globals_:
                    commands.append(f"no {enable}")
                commands.append(f"no {header}")
            commands.extend([header, *settings, "exit", enable])
        elif enable not in globals_:
            commands.append(enable)
    return commands


def main():
    dry_run = os.environ.get("DRY_RUN") == "true"
    monitors = json.loads(os.environ["IX_MONITORS_JSON"])
    model = os.environ["IX_EXPECTED_MODEL"]
    with connect() as conn:
        if not re.search(rf"\b{re.escape(model)}\b", conn.send_command("show version"), re.I):
            raise ValueError(f"Connected router did not identify itself as {model}")
        for monitor in monitors:
            if not monitor.get("use_default_next_hop"):
                continue
            interface = monitor["interface"]
            for attempt in range(4):
                next_hop = default_next_hop(conn.send_command("show ip route"), interface)
                if next_hop or dry_run or attempt == 3:
                    break
                sleep(3)
            if next_hop is None and not dry_run:
                raise ValueError(f"No default route via {interface}; check the mobile router DHCP lease")
            monitor["next_hop"] = next_hop or "<DHCP default gateway>"
        commands = configuration_changes(get_running_config(conn), monitors)
        if commands and not dry_run:
            conn.send_config_set(commands, cmd_verify=False, error_pattern=r"(?m)^[ \t]*%[^\r\n]*")
            if configuration_changes(get_running_config(conn), monitors):
                raise ValueError("Unexpected WAN monitor configuration")
            conn.save_config()
    emit(bool(commands), dry_run, "VRRP WAN monitor configuration", commands)


if __name__ == "__main__":
    try:
        main()
    except ValueError as exc:
        print(f"failed=true msg='{exc}'")
        sys.exit(1)
    except Exception as exc:
        print(f"failed=true msg='Could not configure WAN monitoring: {type(exc).__name__}'")
        sys.exit(1)
