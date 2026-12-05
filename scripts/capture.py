"""Capture on the named firewall interfaces and publish header-only evidence."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timezone
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time

from run_access_tests import classify, prepare_run, probe

INTERFACES = ("fw-user", "fw-server", "fw-mgmt")


def capture(compose, interface, duration, directory, scratch):
    pcap = directory / "pcap"
    temporary = scratch / (interface + ".pcap")
    diagnostic = pcap / (interface + ".tcpdump.txt")
    with temporary.open("xb") as stream, diagnostic.open("xb") as log:
        result = subprocess.run([*compose, "exec", "-T", "fw", "timeout", "-s", "INT", str(duration),
                                 "tcpdump", "-p", "-i", interface, "-n", "-U", "-w", "-"],
                                stdout=stream, stderr=log, timeout=duration + 15)
    if result.returncode not in (0, 124):
        raise RuntimeError(f"tcpdump failed on {interface}, see {diagnostic}")
    output = pcap / temporary.name
    subprocess.run(["./scripts/sanitize_pcap.sh", temporary, output], check=True)
    return output.stat().st_size


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("interface", nargs="?", choices=INTERFACES, default="fw-user")
    parser.add_argument("duration", nargs="?", type=int, default=30)
    parser.add_argument("--flows", action="store_true")
    args = parser.parse_args()
    if args.duration <= 0:
        parser.error("duration must be positive")
    interfaces = INTERFACES if args.flows else (args.interface,)
    compose, directory = prepare_run("segmented", "capture", 1, interfaces=interfaces)
    (directory / "pcap").mkdir()
    matched = True
    with TemporaryDirectory() as tmp, ThreadPoolExecutor() as pool:
        workers = {i: pool.submit(capture, compose, i, args.duration, directory, Path(tmp)) for i in interfaces}
        if args.flows:
            deadline = time.monotonic() + 10
            for interface, worker in workers.items():
                log = directory / "pcap" / (interface + ".tcpdump.txt")
                while not (log.exists() and "listening on" in log.read_text()):
                    if worker.done() or time.monotonic() > deadline:
                        raise RuntimeError(f"capture did not start on {interface}")
                    time.sleep(0.1)
            with (directory / "flows.csv").open("x", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(["timestamp", "policy", "source", "destination", "port", "expected", "observed"])
                for src, dst, port, kind, policy, expected in [
                    ("client", "web", 443, "https", "P01", "success"),
                    ("client", "ssh", 22, "tcp", "P06", "timeout"),
                    ("admin", "ssh", 22, "ssh", "P02", "success"),
                    ("web", "logger", 514, "tcp", "P03", "success"),
                ]:
                    stamp = datetime.now(timezone.utc).isoformat()
                    probe_args = probe(dict(target=dst, port=port, probe=kind))
                    result = subprocess.run([*compose, "exec", "-T", src, *probe_args], text=True,
                                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                    (directory / f"{src}-{dst}.txt").write_text(result.stdout)
                    observed = classify(result, kind)
                    writer.writerow([stamp, policy, src, dst, port, expected, observed])
                    matched &= observed == expected
            if any(w.done() for w in workers.values()):
                raise RuntimeError("capture ended before the final flow completed")
        with (directory / "summary.csv").open("x", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["interface", "duration_seconds", "sanitized_bytes"])
            for interface, worker in workers.items():
                size = worker.result()
                writer.writerow([interface, args.duration, size])
                if args.flows and size == 24:
                    matched = False
    with (directory / "central.log").open("x") as log:
        subprocess.run([*compose, "exec", "-T", "logger", "cat", "/var/log/lab/events.log"], stdout=log, check=True)
    print(directory)
    return 0 if matched else 1


if __name__ == "__main__":
    raise SystemExit(main())
