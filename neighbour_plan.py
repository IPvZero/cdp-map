"""Parse IOS neighbour tables and plan additions only."""

import re
from collections import defaultdict
from dataclasses import dataclass

from ntc_templates.parse import parse_output

MEDIA = {
    "GigabitEthernet": ("Gi", "Gig"),
    "FastEthernet": ("Fa", "Fas"),
    "Ethernet": ("Et", "Eth"),
    "TenGigabitEthernet": ("Te", "Ten"),
    "TwentyFiveGigE": ("Twe",),
    "HundredGigE": ("Hu", "Hun"),
}


def port_name(raw):
    match = re.fullmatch(r"([A-Za-z]+) *(\d+(?:/\d+){0,4})", raw, re.ASCII)
    if match:
        for full, short in MEDIA.items():
            if match[1].lower() in {x.lower() for x in (full, *short)}:
                return full + match[2]
    raise ValueError("Unsupported local Ethernet interface")


def neighbours(protocol, output):
    command = f"show {protocol} neighbors"
    count = re.findall(
        r"(?im)^Total (?:cdp )?entries displayed\s*:\s*(\d+)\s*$", output
    )
    if len(count) != 1 or not re.search(r"(?m)^Device\s+ID", output):
        raise ValueError(f"Missing IOS header or count for {protocol}")
    rows = parse_output(platform="cisco_ios", command=command, data=output)
    if len(rows) != int(count[0]):
        raise ValueError(f"Incomplete {protocol} table")
    for row in rows:
        local = port_name(row["local_interface"])
        name = row["neighbor_name"]
        remote = row["neighbor_interface"]
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,62}", name):
            raise ValueError("Unsupported neighbour name")
        try:
            remote = port_name(remote)
        except ValueError:
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9./:_-]{0,39}", remote):
                raise ValueError("Unsupported remote port") from None
        yield local, (name, remote)


@dataclass(frozen=True)
class Change:
    port: str
    action: str
    detail: str


def current(conn, port):
    output = conn.send_command(f"show running-config interface {port}")
    lines = [line.strip() for line in output.splitlines()]
    if (
        not lines
        or lines[-1] != "end"
        or any(line.startswith("%") for line in lines)
        or [x for x in lines if x.startswith("interface ")] != [f"interface {port}"]
    ):
        raise ValueError(f"Cannot verify existing description for {port}")
    values = [x for x in lines if x.startswith("description ")]
    if len(values) > 1:
        raise ValueError(f"Ambiguous configuration for {port}")
    return values[0][12:] if values else ""


def collect(conn, protocol):
    found = defaultdict(set)
    for source in ("cdp", "lldp") if protocol == "both" else (protocol,):
        for port, peer in neighbours(
            source, conn.send_command(f"show {source} neighbors")
        ):
            found[port].add(peer)
    plan = []
    for port, peers in sorted(found.items()):
        if len(peers) != 1:
            plan.append(Change(port, "SKIP", "multiple neighbour records disagree"))
            continue
        name, remote = next(iter(peers))
        text = f"Connected to {name} via {remote}"
        old = current(conn, port)
        if old:
            plan.append(
                Change(
                    port,
                    "KEEP",
                    "already matches" if old == text else "existing description",
                )
            )
        else:
            plan.append(Change(port, "ADD", text))
    return plan


def display(plan):
    if not plan:
        print("No neighbours found")
    for item in plan:
        print(f"{item.action:5} {item.port:26} {item.detail}")


def execute(conn, protocol, plan):
    if collect(conn, protocol) != plan:
        raise RuntimeError("Discovery or descriptions changed since preview")
    for item in plan:
        if item.action != "ADD":
            continue
        if current(conn, item.port):
            raise RuntimeError(f"{item.port} is no longer empty")
        conn.send_config_set(
            [f"interface {item.port}", f"description {item.detail}"],
            error_pattern=r"(?m)^\s*%",
        )
        if current(conn, item.port) != item.detail:
            raise RuntimeError(f"Could not verify {item.port}")
        print("Verified", item.port)


CDP = """Device ID        Local Intrfce     Holdtme    Capability  Platform  Port ID
edge-1           Gig 1/0/1         145        R S I       C9300     Gig 0/1
edge-2           Gig 1/0/2         130        R S I       C9300     Gig 0/2
phone-1          Gig 1/0/3         123        H           IP Phone  Port1
Total cdp entries displayed : 3
"""
LLDP = """Device ID           Local Intf     Hold-time  Capability      Port ID
edge-1              Gi1/0/1        120        B,R             Gi0/1
edge-2              Gi1/0/2        120        B,R             Gi0/2
bridge-1            Gi1/0/3        120        B               Gi0/3
Total entries displayed: 3
"""


class Demo:
    def __init__(self):
        self.labels = {"GigabitEthernet1/0/2": "Primary uplink"}

    def send_command(self, command):
        if command == "show cdp neighbors":
            return CDP
        if command == "show lldp neighbors":
            return LLDP
        port = command.split()[-1]
        label = self.labels.get(port)
        return (
            f"interface {port}\n" + (f" description {label}\n" if label else "") + "end"
        )
