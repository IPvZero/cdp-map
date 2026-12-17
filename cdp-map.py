"""Preview interface descriptions from CDP or LLDP on one IOS lab device."""

import argparse
import os
from pathlib import Path

from netmiko import ConnectHandler
from nornir import InitNornir

from neighbour_plan import Demo, collect, display, execute


def run_session(conn, host, protocol, apply):
    plan = collect(conn, protocol)
    display(plan)
    if not apply or not any(p.action == "ADD" for p in plan):
        return
    if input(f"Type {host} to apply the ADD rows: ") != host:
        print("Cancelled")
        return
    execute(conn, protocol, plan)


def inspect_host(task, protocol, apply):
    with ConnectHandler(
        device_type="cisco_ios",
        host=task.host.hostname,
        username=os.environ["LAB_USERNAME"],
        password=os.environ["LAB_PASSWORD"],
        secret=os.getenv("LAB_ENABLE_SECRET", ""),
        ssh_strict=True,
        system_host_keys=True,
    ) as conn:
        if not conn.check_enable_mode():
            conn.enable()
        run_session(conn, task.host.name, protocol, apply)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--demo", action="store_true", help="Use sample IOS output without SSH"
    )
    source.add_argument("--host", help="One inventory name")
    parser.add_argument("--protocol", choices=["cdp", "lldp", "both"], default="cdp")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Confirm and apply additions to running config",
    )
    args = parser.parse_args()
    if args.demo:
        if args.apply:
            parser.error("Demo mode cannot apply changes")
        display(collect(Demo(), args.protocol))
        return
    if Path.cwd() != Path(__file__).resolve().parent:
        parser.error("Run from the repository root")
    if not all(os.getenv(k) for k in ("LAB_USERNAME", "LAB_PASSWORD")):
        parser.error("Set LAB_USERNAME and LAB_PASSWORD")
    with InitNornir(config_file="config.yaml") as nr:
        host = nr.inventory.hosts.get(args.host)
        if (
            not host
            or not host.hostname
            or host.hostname == "192.0.2.10"
            or host.platform != "cisco_ios"
        ):
            parser.error("Configure a local Cisco IOS lab host in hosts.yaml first")
        selected = nr.filter(filter_func=lambda h: h.name == args.host)
        result = selected.run(
            task=inspect_host, protocol=args.protocol, apply=args.apply
        )
        if result.failed:
            error = result[args.host][0].exception
            raise SystemExit(
                f"Stopped on {args.host}: {error}. Check running configuration before retrying."
            )


if __name__ == "__main__":
    main()
