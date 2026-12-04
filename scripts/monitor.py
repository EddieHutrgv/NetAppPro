#!/usr/bin/env python3
"""Live segmentation monitor.

Shows, in real time, every connection the core router allowed or blocked between
the VLANs, plus a source-to-destination matrix of counts.

Why read the firewall log instead of sniffing packets: a sniffer on br0.10 sees a
blocked ping exactly like an allowed one, because packets arrive on the interface
before the firewall decides. The nftables rules log each decision (ALLOWED:/BLOCKED:),
so the dashboard shows what the policy actually did.

Run inside the VM:            sudo python3 scripts/monitor.py
Replay a saved log (offline): python3 scripts/monitor.py --replay saved.log
"""
import argparse
import queue
import re
import subprocess
import sys
import threading
import time
from collections import Counter, deque
from datetime import datetime

from rich.console import Group
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

SEGMENTS = {
    "br0.10": "IoT (VLAN 10)",
    "br0.20": "Trusted (VLAN 20)",
    "br0.30": "Guest (VLAN 30)",
    "eth0": "Internet",
}
SOURCES = ["br0.10", "br0.20", "br0.30"]
DESTS = ["br0.10", "br0.20", "br0.30", "eth0"]
FIELD = re.compile(r"\b([A-Z]+)=(\S*)")
RECENT = 15


def parse(line):
    """Turn one nftables kernel-log line into an event dict, or None."""
    if "ALLOWED: " in line:
        verdict = "ALLOWED"
    elif "BLOCKED: " in line:
        verdict = "BLOCKED"
    else:
        return None
    f = dict(FIELD.findall(line))
    proto = f.get("PROTO", "?")
    if proto in ("TCP", "UDP") and "DPT" in f:
        detail = f"{proto}/{f['DPT']}"
    elif proto == "ICMP":
        detail = "ICMP ping" if f.get("TYPE") == "8" else f"ICMP type {f.get('TYPE', '?')}"
    else:
        detail = proto
    return {
        "time": datetime.now().strftime("%H:%M:%S"),
        "verdict": verdict,
        "in": f.get("IN", ""),
        "out": f.get("OUT", ""),
        "src": f.get("SRC", "?"),
        "dst": f.get("DST", "?"),
        "detail": detail,
    }


def render(counts, recent, totals, started):
    up = int(time.time() - started)
    header = Text.assemble(
        ("VLAN Segmentation Monitor", "bold"),
        f"   up {up // 60:02d}:{up % 60:02d}   ",
        (f"allowed {totals['ALLOWED']}", "bold green"),
        "   ",
        (f"blocked {totals['BLOCKED']}", "bold red"),
    )

    matrix = Table(title="Decisions by source -> destination", expand=True)
    matrix.add_column("From \\ To", style="bold")
    for d in DESTS:
        matrix.add_column(SEGMENTS[d], justify="center")
    for s in SOURCES:
        cells = []
        for d in DESTS:
            a, b = counts[(s, d, "ALLOWED")], counts[(s, d, "BLOCKED")]
            if s == d:
                cells.append(Text("same VLAN (switched)", style="dim"))
            elif a == 0 and b == 0:
                cells.append(Text("-", style="dim"))
            else:
                t = Text()
                if a:
                    t.append(f"allowed {a}", style="green")
                if a and b:
                    t.append("  ")
                if b:
                    t.append(f"blocked {b}", style="bold red")
                cells.append(t)
        matrix.add_row(SEGMENTS[s], *cells)

    events = Table(title=f"Last {RECENT} events", expand=True)
    for col in ("Time", "Verdict", "From", "To", "Source IP", "Dest IP", "Traffic"):
        events.add_column(col)
    for e in recent:
        style = "green" if e["verdict"] == "ALLOWED" else "bold red"
        events.add_row(
            e["time"],
            Text(e["verdict"], style=style),
            SEGMENTS.get(e["in"], e["in"]),
            SEGMENTS.get(e["out"], e["out"]),
            e["src"],
            e["dst"],
            e["detail"],
        )
    return Group(Panel(header), matrix, events)


def reader(source, q):
    for line in source:
        ev = parse(line)
        if ev:
            q.put(ev)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--replay", help="read log lines from a file instead of the live kernel log")
    args = ap.parse_args()

    if args.replay:
        source = open(args.replay, encoding="utf-8", errors="replace")
    else:
        try:
            proc = subprocess.Popen(
                ["journalctl", "-k", "-f", "-n", "0", "-o", "cat"],
                stdout=subprocess.PIPE, text=True, errors="replace",
            )
        except FileNotFoundError:
            sys.exit("journalctl not found; run this inside the Ubuntu VM.")
        source = proc.stdout

    q = queue.Queue()
    threading.Thread(target=reader, args=(source, q), daemon=True).start()

    counts, totals = Counter(), Counter()
    recent = deque(maxlen=RECENT)
    started = time.time()

    try:
        with Live(render(counts, recent, totals, started), refresh_per_second=4, screen=False) as live:
            while True:
                try:
                    while True:
                        e = q.get_nowait()
                        counts[(e["in"], e["out"], e["verdict"])] += 1
                        totals[e["verdict"]] += 1
                        recent.appendleft(e)
                except queue.Empty:
                    pass
                live.update(render(counts, recent, totals, started))
                time.sleep(0.25)
    except KeyboardInterrupt:
        print(f"\nStopped. Allowed {totals['ALLOWED']}, blocked {totals['BLOCKED']}.")


if __name__ == "__main__":
    main()
