#!/usr/bin/env python3
"""
インターフェース設定 (4-over-6 Tunnel0.0 含む)
環境変数: IX3315_HOST, IX3315_USER, IX3315_PASSWORD, DRY_RUN
         IX_INTERFACES_JSON, IX_CONNECTOR_TYPES_JSON
"""

from ipaddress import ip_address, ip_network
import json
import os
import re
import sys

from netmiko.exceptions import ConfigInvalidException

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "lib"))
from ix_connect import connect, get_running_config, emit


def get_interface_block(running: str, iface_name: str) -> str:
    """running-config から特定インターフェースのブロックのみ抽出する。

    全体の文字列で検索すると 'no shutdown' や 'ipv6 enable' が別インターフェースに
    存在するため false-positive が発生する。インターフェース単位で照合することで
    それを防ぐ。
    """
    m = re.search(
        r"^interface " + re.escape(iface_name) + r"\n((?:[ \t]+.*\n)*)",
        running,
        re.MULTILINE,
    )
    return m.group(0) if m else ""


def connector_type(running: str, device: str) -> str:
    block = re.search(
        rf"^device {re.escape(device)}[ \t]*\r?\n((?:[ \t]+[^\n]*\n)*)",
        running,
        re.MULTILINE,
    )
    if block:
        setting = re.search(r"^[ \t]+connector-type[ \t]+(\S+)", block[1], re.MULTILINE)
        if setting:
            return setting[1]
    # IX3315 omits the default RJ45 setting from running-config.
    return "rj45"


def normalize_ipv6_iid(value: str) -> str:
    """Convert a 64-bit IID to the NEC IX eight-octet CLI format."""
    value = value.strip()
    if re.fullmatch(r"[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){7}", value):
        return value.lower()
    if re.fullmatch(r"[0-9a-fA-F]{4}(?::[0-9a-fA-F]{4}){3}", value):
        digits = value.replace(":", "").lower()
        return ":".join(digits[i:i + 2] for i in range(0, 16, 2))
    raise ValueError("Invalid IPv6 interface identifier format")


def iface_lines(iface: dict) -> list[str]:
    lines = []

    if iface.get("description"):
        lines.append(f"  description {iface['description']}")
    if iface.get("encapsulation"):
        lines.append(f"  encapsulation {iface['encapsulation']}")
    if iface.get("tunnel_mode"):
        lines.append(f"  tunnel mode {iface['tunnel_mode']}")
    if iface.get("tunnel_destination"):
        lines.append(f"  tunnel destination {iface['tunnel_destination']}")
    if iface.get("tunnel_source"):
        lines.append(f"  tunnel source {iface['tunnel_source']}")
    # IKEv2 トンネル固有 (tunnel mode ipsec-ikev2 の場合)
    if iface.get("ikev2_connect_type"):
        lines.append(f"  ikev2 connect-type {iface['ikev2_connect_type']}")
    if iface.get("ikev2_ipsec_pre_fragment"):
        lines.append("  ikev2 ipsec pre-fragment")
    if iface.get("ikev2_outgoing_interface"):
        lines.append(f"  ikev2 outgoing-interface {iface['ikev2_outgoing_interface']}")
    if iface.get("ikev2_child_pfs"):
        lines.append(f"  ikev2 child-pfs {iface['ikev2_child_pfs']}")
    for p in iface.get("ikev2_child_proposals", []):
        lines.append(f"  ikev2 child-proposal {p}")
    for p in iface.get("ikev2_sa_proposals", []):
        lines.append(f"  ikev2 sa-proposal {p}")
    if iface.get("ikev2_peer"):
        peer = iface["ikev2_peer"]
        lines.append(f"  ikev2 peer {peer} authentication psk id ipv4 {peer}")
    if iface.get("ip_address"):
        lines.append(f"  ip address {iface['ip_address']}")
    if vrrp := iface.get("vrrp"):
        group = f"vrrp {vrrp['id']}"
        lines.extend([
            f"  {group} ip {vrrp['vip']}",
            f"  {group} ip virtual-host",
            f"  {group} priority {vrrp['priority']}",
        ])
    if iface.get("ip_unnumbered"):
        lines.append(f"  ip unnumbered {iface['ip_unnumbered']}")
    if iface.get("ip_policy_route_map"):
        lines.append(f"  ip policy route-map {iface['ip_policy_route_map']}")
    if iface.get("ip_dhcp_binding"):
        lines.append(f"  ip dhcp binding {iface['ip_dhcp_binding']}")
    if iface.get("ip_filter_in"):
        f = iface["ip_filter_in"]
        lines.append(f"  ip filter {f['list']} {f['seq']} in")
    if iface.get("ip_filter_out"):
        f = iface["ip_filter_out"]
        lines.append(f"  ip filter {f['list']} {f['seq']} out")
    if iface.get("ip_tcp_adjust_mss"):
        lines.append(f"  ip tcp adjust-mss {iface['ip_tcp_adjust_mss']}")
    if iface.get("ip_napt_enable"):
        lines.append("  ip napt enable")
    if iface.get("ip_napt_eim_mode"):
        lines.append("  ip napt eim-mode")
    if iface.get("ipv6_enable"):
        lines.append("  ipv6 enable")
    if iface.get("ipv6_interface_identifier"):
        iid = normalize_ipv6_iid(iface["ipv6_interface_identifier"])
        lines.append(f"  ipv6 interface-identifier {iid}")
    if iface.get("ipv6_traffic_class"):
        lines.append(f"  ipv6 traffic-class {iface['ipv6_traffic_class']}")
    if iface.get("ipv6_autoselect"):
        lines.append("  ipv6 autoselect enable")
    if "ipv6_autoselect_ra_delay" in iface:
        lines.append(f"  ipv6 autoselect ra-delay {iface['ipv6_autoselect_ra_delay']}")
    if iface.get("ipv6_dhcp_client"):
        lines.append(f"  ipv6 dhcp client {iface['ipv6_dhcp_client']}")
    if iface.get("ipv6_dhcp_server"):
        lines.append(f"  ipv6 dhcp server {iface['ipv6_dhcp_server']}")
    if iface.get("ipv6_nd_proxy"):
        lines.append(f"  ipv6 nd proxy {iface['ipv6_nd_proxy']}")
    if iface.get("ipv6_nd_ra"):
        lines.append("  ipv6 nd ra enable")
    if iface.get("ipv6_nd_ra_other_config_flag"):
        lines.append("  ipv6 nd ra other-config-flag")
    for f in iface.get("ipv6_filters_in", []):
        lines.append(f"  ipv6 filter {f['list']} {f['seq']} in")
    for f in iface.get("ipv6_filters_out", []):
        lines.append(f"  ipv6 filter {f['list']} {f['seq']} out")
    if iface.get("bridge_group"):
        lines.append(f"  bridge-group {iface['bridge_group']}")
    if iface.get("http_server_ip_enable"):
        lines.append("  http-server ip enable")
    if iface.get("auto_connect"):
        lines.append("  auto-connect")

    if iface.get("shutdown"):
        lines.append("  shutdown")
    else:
        lines.append("  no shutdown")

    return lines


def validate_vlan_layout(ifaces: list[dict], profiles: list[dict]) -> None:
    by_name = {iface["name"]: iface for iface in ifaces}
    dhcp_by_name = {profile["name"]: profile for profile in profiles}
    lan_trunk = os.environ.get("IX_LAN_TRUNK", "GigaEthernet2")
    trunks = [lan_trunk, *json.loads(os.environ.get("IX_ADDITIONAL_TRUNKS_JSON", "[]"))]
    if (
        "BVI1" not in by_name
        or by_name["BVI1"].get("bridge_group") != 1
        or by_name["BVI1"].get("ip_dhcp_binding") != "main"
        or any(by_name.get(f"{trunk}.0", {}).get("bridge_group") != 1 for trunk in trunks)
    ):
        raise ValueError("Native LAN must use BVI1 on every trunk")
    validate_gateway(by_name["BVI1"], ip_network("192.168.0.0/24"), 1, dhcp_by_name["main"])
    for bvi in ifaces:
        if not bvi["name"].startswith("BVI"):
            continue
        number = bvi["bridge_group"]
        name = bvi["description"]
        if bvi["name"] == "BVI1":
            continue
        network = ip_network(f"192.168.{number}.0/24")
        ports = [by_name.get(f"{trunk}.{number}", {}) for trunk in trunks]
        if (
            bvi["name"] != f"BVI{number}"
            or any(
                port.get("bridge_group") != number
                or port.get("description") != name
                or port.get("encapsulation", "").split()[:2] != ["dot1q", str(number)]
                for port in ports
            )
            or bvi.get("ip_dhcp_binding", name.lower()) != name.lower()
            or ip_network(bvi["ip_address"], strict=False) != network
        ):
            raise ValueError(f"{name}: VLAN, IX interface and IPv4 network must use the same number")

        validate_gateway(bvi, network, number, dhcp_by_name.get(name.lower()))


def validate_gateway(iface, network, number, profile):
    real = ip_address(iface["ip_address"].split("/")[0])
    if ip_network(iface["ip_address"], strict=False) != network:
        raise ValueError(f"{iface['name']}: real IP is outside {network}")
    vrrp = iface.get("vrrp")
    gateway = ip_address(vrrp["vip"]) if vrrp else real
    if vrrp and (vrrp["id"] != number or gateway not in network or gateway == real):
        raise ValueError(f"{iface['name']}: invalid VRRP group or VIP")
    if profile is None:
        return
    if profile.get("default_gateway") != str(gateway):
        raise ValueError(f"{iface['name']}: DHCP must advertise {gateway}")
    first, last = map(ip_address, profile["assignable_range"].split())
    fixed = {ip_address(entry["ip"]) for entry in profile.get("fixed_assignments", [])}
    if first > last or any(address not in network for address in {first, last, *fixed}):
        raise ValueError(f"{iface['name']}: DHCP assignments must be in {network}")
    if any(first <= address <= last or address in fixed for address in {real, gateway}):
        raise ValueError(f"{iface['name']}: DHCP pool overlaps its gateway or real IP")


def check_vlan_cutover(running: str, ifaces: list[dict]) -> None:
    legacy = json.loads(os.environ["IX_VLAN_LEGACY_JSON"])
    cutover = set(json.loads(os.environ["IX_VLAN_CUTOVER_JSON"]))
    identity = ("encapsulation ", "bridge-group ", "ip address ", "ip dhcp binding ")
    blockers = []
    if re.search(r"(?m)^(?:interface Tunnel2\.0|ip route 10\.0\.0\.0/16 Tunnel2\.0)\b", running):
        blockers.append("Remove the unused OCI VPN (Tunnel2.0 and its static route)")
    legacy_profiles = set(json.loads(os.environ["IX_VLAN_LEGACY_DHCP_JSON"]))
    configured_profiles = set(re.findall(r"^ip dhcp profile (\S+)", running, re.MULTILINE))
    configured_bindings = set(re.findall(r"^\s*ip dhcp binding (\S+)", running, re.MULTILINE))
    for profile in sorted(legacy_profiles & (configured_profiles | configured_bindings)):
        blockers.append(f"{profile}: legacy DHCP profile or binding remains")

    work_profile = re.search(r"^ip dhcp profile work\n((?:[ \t]+[^\n]*\n)*)", running, re.MULTILINE)
    if work_profile and re.search(r"(?:^|\s)192\.168\.32\.", work_profile.group(1)):
        blockers.append("work: legacy DHCP range or gateway remains")

    for name in legacy:
        block = get_interface_block(running, name)
        if any(line.strip().startswith(identity) for line in block.splitlines()):
            blockers.append(f"{name}: legacy VLAN configuration remains")

    for iface in ifaces:
        name = iface["name"]
        if name not in cutover:
            continue
        intended = {line.strip() for line in iface_lines(iface)}
        configured = get_interface_block(running, name).splitlines()[1:]
        if vrrp := iface.get("vrrp"):
            old = f"ip address {vrrp['vip']}/24"
            configured = [line for line in configured if line.strip() != old]
        if any(
            line.strip().startswith((*identity, "description ")) and line.strip() not in intended
            for line in configured
        ):
            blockers.append(f"{name}: existing configuration conflicts with the new VLAN")

    if blockers:
        print("\n".join(blockers))
        sys.exit(1)


def main() -> None:
    dry_run = os.environ.get("DRY_RUN", "false").lower() == "true"
    ifaces = json.loads(os.environ.get("IX_INTERFACES_JSON", "[]"))

    with connect() as conn:
        expected_model = os.environ.get("IX_EXPECTED_MODEL")
        if expected_model:
            version = conn.send_command("show version")
            if not re.search(r"\b" + re.escape(expected_model) + r"\b", version, re.IGNORECASE):
                print(f"Connected router did not identify itself as {expected_model}")
                sys.exit(1)
        running = get_running_config(conn)

    if sys.argv[1:] == ["--check-vlan-cutover"]:
        try:
            validate_vlan_layout(ifaces, json.loads(os.environ["IX_DHCP_PROFILES_JSON"]))
        except (KeyError, ValueError) as exc:
            print(f"Invalid VLAN definition: {exc}")
            sys.exit(1)
        check_vlan_cutover(running, ifaces)
        return

    connectors = json.loads(os.environ.get("IX_CONNECTOR_TYPES_JSON", "{}"))
    missing_blocks: list[tuple[str, list[str]]] = []
    diff: list[str] = []
    for device, desired in connectors.items():
        current = connector_type(running, device)
        if current != desired:
            header = f"device {device}"
            missing_blocks.append((header, [f"  connector-type {desired}"]))
            diff.extend([f"{header}:", f"  - connector-type {current}", f"  + connector-type {desired}"])

    for iface in ifaces:
        lines = iface_lines(iface)
        iface_block = get_interface_block(running, iface["name"])
        configured = {line.strip() for line in iface_block.splitlines()}
        missing = [line for line in lines if line.strip() not in configured]
        if (vrrp := iface.get("vrrp")) and f"ip address {vrrp['vip']}/24" in configured:
            missing.insert(0, f"  no ip address {vrrp['vip']}/24")
            desired = f"  ip address {iface['ip_address']}"
            if desired not in missing:
                missing.insert(1, desired)
        if missing:
            name = f"interface {iface['name']}"
            missing_blocks.append((name, missing))
            diff.extend([f"{name}:", *(f"  + {line.strip()}" for line in missing)])

    if not missing_blocks:
        emit(False, dry_run, "Interfaces already configured")
        return

    if dry_run:
        emit(True, True, f"Would update {len(missing_blocks)} block(s)", diff)
        return

    # device を先に設定し、その後にインターフェースを1つずつ設定する。
    # 一括送信するとNEC IXがBVI/サブインターフェース
    # 作成時に出力するメッセージでNetmikoのプロンプト検出が失敗するため。
    with connect() as conn:
        for name, lines in missing_blocks:
            try:
                conn.send_config_set(
                    [name, *lines, "  exit"],
                    read_timeout=60,
                    cmd_verify=False,
                    error_pattern=r"(?m)^[ \t]*%[^\r\n]*",
                )
            except ConfigInvalidException as exc:
                print(f"failed=true msg='IX returned a CLI diagnostic in {name}'\n{exc}")
                sys.exit(1)
            except Exception as exc:
                print(f"failed=true msg='{type(exc).__name__} while configuring {name}'")
                sys.exit(1)

        if connectors:
            running = get_running_config(conn)
            for device, desired in connectors.items():
                if connector_type(running, device) != desired:
                    print(f"failed=true msg='Unexpected connector-type on {device}'")
                    sys.exit(1)

        running = get_running_config(conn)
        for iface in ifaces:
            if vrrp := iface.get("vrrp"):
                configured = {line.strip() for line in get_interface_block(running, iface["name"]).splitlines()}
                expected = {line.strip() for line in iface_lines(iface) if line.strip().startswith(("ip address ", "vrrp "))}
                if not expected <= configured or f"ip address {vrrp['vip']}/24" in configured:
                    print(f"failed=true msg='Unexpected VRRP configuration on {iface['name']}'")
                    sys.exit(1)

        conn.save_config()

    emit(True, False, f"Updated {len(missing_blocks)} block(s)", diff)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"changed=false failed=true msg='{type(e).__name__} while processing interfaces'")
        sys.exit(1)
