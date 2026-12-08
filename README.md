# Segmented Home Network with VLANs

A small "home network" built on one Linux machine. A VLAN-aware bridge acts as the switch, VLAN interfaces act as the router, and an nftables default-deny firewall keeps three segments apart:

| VLAN | Segment | Subnet | Allowed to reach |
|---|---|---|---|
| 10 | Untrusted IoT | 10.0.10.0/24 | Internet only |
| 20 | Trusted laptop | 10.0.20.0/24 | Everything |
| 30 | Guest | 10.0.30.0/24 | Internet, plus one web service at 10.0.20.50:80 |

Each "device" is a Linux network namespace, so the whole lab runs inside a single Ubuntu VM. A live dashboard shows every connection the firewall allows or blocks.

**Demo video:** submitted with the course report.

## How it works

```
                 Internet
                    |
          eth0 (VM uplink, NAT)
                    |
        nftables firewall (default drop)
           /        |         \
       br0.10     br0.20     br0.30      <- router interfaces / gateways
           \        |         /
        br0: VLAN-aware bridge (switch)
          |         |          |
        p-iot     p-lap     p-guest      <- access ports (untagged)
          |         |          |
         iot       lap       guest       <- network namespaces (hosts)
      10.0.10.10 10.0.20.10 10.0.30.10
```

VLANs separate the hosts at Layer 2, but the router joins them again at Layer 3. The firewall's `forward` chain is what enforces the policy: every cross-VLAN packet is either matched by an allow rule or logged as `BLOCKED` and dropped.

## Requirements

- Ubuntu 24.04 (tested in a Multipass VM on macOS)
- Root access (`sudo`)
- Packages:

```bash
sudo apt update
sudo apt install -y nftables tcpdump python3-rich curl
```

To create the VM on a Mac:

```bash
brew install --cask multipass
multipass launch 24.04 --name vlan --cpus 2 --memory 2G --disk 10G
multipass mount ~/vlan-lab vlan:/home/ubuntu/vlan-lab   # optional: share this repo folder
multipass shell vlan
```

## Quick start

Run these inside the VM, from the repository folder:

```bash
# 1. Build the bridge, VLANs and hosts, and load the firewall
sudo ./scripts/setup-topology.sh

# 2. Give the hosts DNS (only needed once per VM)
for n in iot lap guest; do
  sudo mkdir -p /etc/netns/$n
  echo "nameserver 1.1.1.1" | sudo tee /etc/netns/$n/resolv.conf
done

# 3. Run the policy tests (expect 10 passed, 0 failed)
sudo ./scripts/test-matrix.sh
```

If the VM's internet-facing interface is not `eth0` (check with `ip route show default`), replace `eth0` in `configs/nftables.conf`.

## Live monitor

Use two terminals inside the VM:

```bash
# Terminal 1: the dashboard
sudo python3 scripts/monitor.py

# Terminal 2: generate traffic every 5 seconds
sudo ./scripts/test-matrix.sh --loop
```

Press Ctrl-C in both to stop.

## Useful commands

```bash
bridge vlan show                                  # switch port / VLAN table
sudo nft list ruleset                             # loaded firewall rules
sudo ip netns exec iot ping -c2 10.0.20.10        # run a command "on" a host
sudo journalctl -k | grep BLOCKED | tail          # recent drops
sudo tcpdump -i br0 -e -nn vlan                   # see 802.1Q tags
sudo ./scripts/teardown-topology.sh               # remove everything
```

## Repository layout

| Path | Purpose |
|---|---|
| `scripts/setup-topology.sh` | Builds the bridge, VLANs, namespaces and addresses, then loads the firewall |
| `scripts/teardown-topology.sh` | Removes everything the setup created |
| `configs/nftables.conf` | Firewall policy (default deny, logging) and NAT |
| `scripts/test-matrix.sh` | Runs the 10 policy tests and prints PASS or FAIL |
| `scripts/monitor.py` | Live dashboard of allowed and blocked connections |
| `captures/` | Packet captures showing 802.1Q VLAN tags |

## Demo: before and after the firewall

```bash
sudo nft flush ruleset                          # remove the firewall
sudo ip netns exec iot ping -c2 10.0.20.10      # IoT reaches the laptop: 0% loss
sudo nft -f configs/nftables.conf               # load the firewall
sudo ip netns exec iot ping -c2 -W1 10.0.20.10  # same ping: 100% loss
```

## Expected test results

| Test | Expected |
|---|---|
| IoT -> Trusted laptop | Blocked |
| IoT -> Guest | Blocked |
| IoT -> Internet | Allowed |
| Trusted -> IoT, Guest, Internet | Allowed |
| Guest -> web service 10.0.20.50:80 | Allowed |
| Guest -> Trusted laptop, IoT | Blocked |
| Guest -> Internet | Allowed |

## Troubleshooting

| Problem | Fix |
|---|---|
| `command not found` when running a script | Run it from the repository folder (`cd ~/vlan-lab`), or use `sudo bash scripts/<name>.sh` |
| `RTNETLINK answers: File exists` | The topology is already built. Run `sudo ./scripts/teardown-topology.sh`, then setup again |
| `Cannot open network namespace` | The VM restarted. Run `sudo ./scripts/setup-topology.sh` |
| Internet tests fail but pings work | Add the DNS files from Quick start step 2 |
| Internet tests fail entirely | Check the uplink name with `ip route show default` and update `eth0` in `configs/nftables.conf` |
| `tcpdump: Couldn't change ownership of savefile` | Write to `/tmp` first, then copy into `captures/` |
| `No module named 'rich'` | `sudo apt install -y python3-rich` |

## Notes

The namespaces and firewall rules live in memory and disappear when the VM restarts. Run `sudo ./scripts/setup-topology.sh` again to rebuild them.

Built as a final project for a computer networks course.
