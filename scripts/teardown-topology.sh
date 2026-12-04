#!/bin/bash
for n in iot lap guest; do
  ip netns del "$n" 2>/dev/null || true
done
ip link del br0 2>/dev/null || true
nft flush ruleset 2>/dev/null || true
echo "Topology removed."
nft flush ruleset 2>/dev/null || true
