# cdp-map

Preview interface descriptions on a Cisco IOS switch using CDP, LLDP or both. The script fills empty descriptions on one switch at a time. Existing descriptions stay in place.

## Try it offline

From the repository root with Python 3.11 or later:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python cdp-map.py --demo --protocol both
```

The demo passes sample IOS command output through the same TextFSM parsers used for live discovery. It requires no SSH session or credentials.

```text
ADD   GigabitEthernet1/0/1       Connected to edge-1 via GigabitEthernet0/1
KEEP  GigabitEthernet1/0/2       existing description
SKIP  GigabitEthernet1/0/3       multiple neighbour records disagree
```

On the first link, CDP reports `Gig 0/1` and LLDP reports `Gi0/1`. Both refer to the same port. On the third link, the protocols report different devices. Investigate that port manually.

## Preview a lab switch

1. In a local copy of `hosts.yaml`, replace the documentation address with your switch address. Keep your local inventory out of commits.
2. Check the SSH host key independently and add it to your known hosts. Set `LAB_USERNAME` and `LAB_PASSWORD` in your environment. Use `LAB_ENABLE_SECRET` if the switch requires it.
3. Run the preview. The account needs access to the selected neighbour commands and `show running-config interface`.

```sh
python cdp-map.py --host lab-switch --protocol both
```

Select `cdp` (default) or `lldp` if only one protocol runs in your lab. With `both`, the script combines both tables. A port reported by only one protocol can still qualify. Multiple distinct peers on a port always produce SKIP. Missing table counts, unsupported interface names or unreadable configurations stop the plan.

## Apply additions

Check the proposed names and ports against your topology. Neighbour advertisements can be wrong. Use a trusted lab.

```sh
python cdp-map.py --host lab-switch --protocol both --apply
```

Type the inventory name when prompted. The script repeats discovery, checks the plan for changes and rechecks each empty description before sending commands. It reads each description back after writing. Changes affect running configuration only. If a later port fails, earlier changes remain. Review them before retrying or saving.

## Tests and compatibility

Run `python -m unittest -v` from the repository root. Tests use simulated switches and sample IOS output. IOS releases vary in output format, so preview on your own lab image before applying.

The [original CDP lesson](https://github.com/IPvZero/cdp-map/tree/f39b7a2e20c596b64ea6695614e0c6cb57552d5c) used Nornir 2 and Genie. This version uses Nornir 3, Netmiko and NTC Templates. The [standalone LLDP lesson](https://github.com/IPvZero/LLDP-Map) remains available. Both older scripts can send changes immediately.
