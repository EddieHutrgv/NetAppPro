#!/bin/bash
# CORE = root namespace (VLAN-aware bridge + router interfaces)
# Namespaces iot / lap / guest = endpoints on VLANs 10 / 20 / 30
set -euo pipefail

P=${PREFIX:-10.0}
declare -A VID=( [iot]=10 [lap]=20 [guest]=30 )

sysctl -qw net.ipv4.ip_forward=1

ip link add br0 type bridge vlan_filtering 1
ip link set br0 up

for n in iot lap guest; do
  v=${VID[$n]}

  ip netns add "$n"
  ip link add "p-$n" type veth peer name eth0 netns "$n"

  ip link set "p-$n" master br0
  ip link set "p-$n" up
  bridge vlan del dev "p-$n" vid 1
  bridge vlan add dev "p-$n" vid "$v" pvid untagged

  bridge vlan add dev br0 vid "$v" self
  ip link add link br0 name "br0.$v" type vlan id "$v"
  ip addr add "$P.$v.1/24" dev "br0.$v"
  ip link set "br0.$v" up

  ip netns exec "$n" ip link set lo up
  ip netns exec "$n" ip link set eth0 up
  ip netns exec "$n" ip addr add "$P.$v.10/24" dev eth0
  ip netns exec "$n" ip route add default via "$P.$v.1"
done

# second address on the laptop = the one service the guest may reach
ip netns exec lap ip addr add "$P.20.50/24" dev eth0

echo "Topology up. Try: sudo ip netns exec iot ping -c2 $P.10.1"
nft -f "$(dirname "$0")/../configs/nftables.conf" && echo "Firewall loaded."
