import runpy
import unittest
from unittest.mock import patch

from nornir import InitNornir

from neighbour_plan import (
    CDP,
    LLDP,
    Demo,
    collect,
    current,
    execute,
    neighbours,
    port_name,
)

cli = runpy.run_path("cdp-map.py")


class Switch(Demo):
    def __init__(self):
        super().__init__()
        self.writes = []

    def send_config_set(self, commands, **kwargs):
        self.writes.append(commands)
        self.labels[commands[0].split()[1]] = commands[1].removeprefix("description ")


class Tests(unittest.TestCase):
    def setUp(self):
        self.conn = Switch()

    def test_cdp(self):
        self.assertEqual(len(list(neighbours("cdp", CDP))), 3)

    def test_lldp(self):
        self.assertEqual(len(list(neighbours("lldp", LLDP))), 3)

    def test_aliases(self):
        self.assertEqual(port_name("Gig 1/0/1"), port_name("Gi1/0/1"))

    def test_invalid_port(self):
        for name in ["Gi0/1\nreload", "Vl100", "Gi0/1;", "Gi0/2.30"]:
            with self.assertRaises(ValueError):
                port_name(name)

    def test_invalid_neighbour(self):
        with self.assertRaises(ValueError):
            list(neighbours("cdp", CDP.replace("edge-1", "bad;id")))

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            list(neighbours("cdp", CDP.replace(": 3", ": 4")))

    def test_missing_footer(self):
        with self.assertRaises(ValueError):
            list(neighbours("lldp", "% Invalid input"))

    def test_unknown_config(self):
        with (
            patch.object(self.conn, "send_command", return_value="% Invalid"),
            self.assertRaises(ValueError),
        ):
            current(self.conn, "GigabitEthernet1/0/1")

    def test_combined(self):
        self.assertEqual(
            [p.action for p in collect(self.conn, "both")], ["ADD", "KEEP", "SKIP"]
        )

    def test_preview(self):
        cli["run_session"](self.conn, "lab", "both", False)
        self.assertFalse(self.conn.writes)

    def test_decline(self):
        with patch("builtins.input", return_value="wrong"):
            cli["run_session"](self.conn, "lab", "both", True)
        self.assertFalse(self.conn.writes)

    def test_apply_once(self):
        with patch("builtins.input", return_value="lab"):
            cli["run_session"](self.conn, "lab", "both", True)
        self.assertEqual(
            self.conn.writes,
            [
                [
                    "interface GigabitEthernet1/0/1",
                    "description Connected to edge-1 via GigabitEthernet0/1",
                ]
            ],
        )
        self.assertEqual(
            [p.action for p in collect(self.conn, "both")], ["KEEP", "KEEP", "SKIP"]
        )

    def test_drift(self):
        plan = collect(self.conn, "both")
        self.conn.labels[plan[0].port] = "New manual label"
        with self.assertRaises(RuntimeError):
            execute(self.conn, "both", plan)
        self.assertFalse(self.conn.writes)

    def test_failed_readback(self):
        plan = collect(self.conn, "both")
        with (
            patch.object(self.conn, "send_config_set"),
            self.assertRaises(RuntimeError),
        ):
            execute(self.conn, "both", plan)

    def test_inventory(self):
        with InitNornir(config_file="config.yaml") as nr:
            self.assertEqual(nr.inventory.hosts["lab-switch"].platform, "cisco_ios")

    def test_nornir_session(self):
        with (
            InitNornir(config_file="config.yaml") as nr,
            patch.dict("os.environ", LAB_USERNAME="demo", LAB_PASSWORD="demo"),
            patch.dict(
                cli["inspect_host"].__globals__, ConnectHandler=self.mock_connect
            ),
        ):
            result = nr.filter(filter_func=lambda h: h.name == "lab-switch").run(
                task=cli["inspect_host"], protocol="both", apply=False
            )
            self.assertFalse(result.failed)
            self.assertEqual(list(result), ["lab-switch"])

    def mock_connect(self, **kwargs):
        from contextlib import nullcontext

        self.assertTrue(kwargs["ssh_strict"])
        self.conn.check_enable_mode = lambda: True
        return nullcontext(self.conn)
