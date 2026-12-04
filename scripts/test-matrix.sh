#!/bin/bash
# Runs the segmentation test matrix and prints PASS/FAIL against the expected policy.
# Starts the guest-allowed web service (10.0.20.50:80 on the laptop) if it isn't running.
#
# Usage:  sudo ./scripts/test-matrix.sh          run once
#         sudo ./scripts/test-matrix.sh --loop   repeat every 5 s (traffic for the live monitor)

GREEN=$'\e[32m'; RED=$'\e[31m'; BOLD=$'\e[1m'; RESET=$'\e[0m'

if [ "$(id -u)" -ne 0 ]; then echo "Run with sudo."; exit 1; fi

started_server=""
if ! ip netns exec lap ss -ltn | grep -q '10.0.20.50:80'; then
  ip netns exec lap python3 -m http.server 80 --bind 10.0.20.50 >/dev/null 2>&1 &
  started_server=$!
  sleep 1
fi
trap '[ -n "$started_server" ] && kill "$started_server" 2>/dev/null' EXIT

check() {  # check <OK|BLOCKED> <description> <namespace> <command...>
  local expect=$1 desc=$2 ns=$3 got; shift 3
  if ip netns exec "$ns" "$@" >/dev/null 2>&1; then got=OK; else got=BLOCKED; fi
  if [ "$got" = "$expect" ]; then
    printf "%sPASS%s  %-42s expected %-8s got %s\n" "$GREEN" "$RESET" "$desc" "$expect" "$got"; pass=$((pass+1))
  else
    printf "%sFAIL%s  %-42s expected %-8s got %s\n" "$RED" "$RESET" "$desc" "$expect" "$got"; fail=$((fail+1))
  fi
}

run_matrix() {
  pass=0; fail=0
  echo "${BOLD}Segmentation test matrix  $(date '+%Y-%m-%d %H:%M:%S')${RESET}"
  check BLOCKED "IoT -> Trusted laptop (ping)"        iot   ping -c1 -W1 10.0.20.10
  check BLOCKED "IoT -> Guest (ping)"                 iot   ping -c1 -W1 10.0.30.10
  check OK      "IoT -> Internet (HTTP)"              iot   curl -m5 -sf -o /dev/null http://example.com
  check OK      "Trusted -> IoT (ping)"               lap   ping -c1 -W1 10.0.10.10
  check OK      "Trusted -> Guest (ping)"             lap   ping -c1 -W1 10.0.30.10
  check OK      "Trusted -> Internet (HTTP)"          lap   curl -m5 -sf -o /dev/null http://example.com
  check OK      "Guest -> allowed service :80"        guest curl -m3 -sf -o /dev/null http://10.0.20.50
  check BLOCKED "Guest -> Trusted laptop (ping)"      guest ping -c1 -W1 10.0.20.10
  check BLOCKED "Guest -> IoT (ping)"                 guest ping -c1 -W1 10.0.10.10
  check OK      "Guest -> Internet (HTTP)"            guest curl -m5 -sf -o /dev/null http://example.com
  echo "${BOLD}Result: ${GREEN}${pass} passed${RESET}${BOLD}, ${RED}${fail} failed${RESET}"
}

if [ "$1" = "--loop" ]; then
  while true; do run_matrix; echo; sleep 5; done
else
  run_matrix
  [ "$fail" -eq 0 ]
fi
