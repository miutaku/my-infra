from collections import Counter
from ipaddress import ip_address
from pathlib import Path
import unittest

import yaml

from configure_network_monitor import configuration_changes, default_next_hop


class FailoverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ansible = Path(__file__).resolve().parents[1]
        cls.primary = yaml.safe_load((ansible / "ix3315/group_vars/all.yml").read_text())
        cls.backup = yaml.safe_load((ansible / "ix2215/group_vars/all.yml").read_text())

    def test_failover_configuration(self):
        primary = {i["vrrp"]["id"]: i for i in self.primary["ix_base_interfaces"] if "vrrp" in i}
        backup = {i["vrrp"]["id"]: i for i in self.backup["ix_interfaces"] if "vrrp" in i}
        self.assertEqual(primary.keys(), backup.keys())
        self.assertEqual(set(primary), {1, 10, 11, 15, 20, 25})
        for router in (self.primary, self.backup):
            monitored = Counter(vrid for monitor in router["ix_network_monitors"] for vrid in monitor["vrids"])
            self.assertEqual(monitored, Counter(primary.keys()))
        work_monitor = next(m for m in self.primary["ix_network_monitors"] if m["interface"] == "Tunnel3.0")
        self.assertEqual(work_monitor["vrids"], [25])
        for monitor in self.primary["ix_network_monitors"]:
            for vrid in monitor["vrids"]:
                master, standby = primary[vrid]["vrrp"], backup[vrid]["vrrp"]
                self.assertEqual(master["vip"], standby["vip"])
                self.assertNotEqual(primary[vrid]["ip_address"], backup[vrid]["ip_address"])
                self.assertLess(master["priority"] - monitor["decrement"], standby["priority"])
                self.assertLess(standby["priority"], master["priority"])
        for profiles in (self.primary["ix_dhcp_profiles"], self.backup["ix_dhcp_profiles"]):
            for profile in profiles:
                first, last = map(ip_address, profile["assignable_range"].split())
                for gateways in (primary, backup):
                    for iface in gateways.values():
                        address = ip_address(iface["ip_address"].split("/")[0])
                        self.assertFalse(first <= address <= last)
        primary_work = next(p for p in self.primary["ix_dhcp_profiles"] if p["name"] == "work")
        backup_work, = self.backup["ix_dhcp_profiles"]
        self.assertEqual(primary_work["default_gateway"], backup_work["default_gateway"])
        self.assertLess(ip_address(primary_work["assignable_range"].split()[1]),
                        ip_address(backup_work["assignable_range"].split()[0]))

    def test_mobile_default_next_hop_and_monitor_reapply(self):
        table = "S*   0.0.0.0/0 [0/1] via 192.168.200.1, GigaEthernet0.0, 0:02:53"
        self.assertIsNone(default_next_hop(table, "GigaEthernet0.1"))
        monitor, = self.backup["ix_network_monitors"]
        mobile = {**monitor, "next_hop": default_next_hop(table, monitor["interface"])}
        header, *settings, _, enable = configuration_changes("", [mobile])
        self.assertIn("event 10 ip unreach-host 1.1.1.1 GigaEthernet0.0 192.168.200.1", settings)
        running = "\n".join([header, *(f"  {line}" for line in settings), "!", enable, ""])
        self.assertEqual(configuration_changes(running, [mobile]), [])
        changed = configuration_changes(running, [{**mobile, "next_hop": "192.168.201.1"}])
        self.assertEqual(changed[:2], [f"no {enable}", f"no {header}"])


if __name__ == "__main__":
    unittest.main()
