"""Exercise known lab services and preserve each tool's actual output."""

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

import yaml


def output(*args):
    return subprocess.check_output(args, text=True).rstrip("\n")


def probe(case):
    target = case["target"]
    if case["probe"] == "ping":
        return ["ping", "-n", "-c", "1", "-W", "3", target]
    port = str(case["port"])
    if case["probe"] == "https":
        return ["curl", "--fail", "--show-error", "--silent", "--max-time", "5",
                "--noproxy", "*", "--cacert", "/run/tls/ca.pem", f"https://{target}:{port}/"]
    if case["probe"] == "ssh":
        return ["ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=accept-new",
                "-o", "ConnectTimeout=3", "-o", "IdentitiesOnly=yes",
                "-i", "/run/keys/admin", "-p", port, f"lab@{target}", "true"]
    if case["probe"] == "tcp":
        return ["nc", "-zv", "-w", "3", target, port]
    raise ValueError(f"Unknown probe: {case['probe']}")


def classify(result, kind):
    if result.returncode == 0:
        return "success"
    diagnostic = result.stdout.lower()
    if kind == "ping" and result.returncode == 1 and "100% packet loss" in diagnostic and "unreachable" not in diagnostic:
        return "timeout"
    if "permission denied (publickey)" in diagnostic:
        return "denied"
    if "connection refused" in diagnostic:
        return "refused"
    if "timed out" in diagnostic or "timeout expired" in diagnostic:
        return "timeout"
    return "error"


def input_hashes():
    paths = [Path("Makefile"), Path(".dockerignore")]
    for folder in ("compose", "fw", "hosts", "policy", "tests", "scripts", "mk"):
        paths.extend(p for p in Path(folder).rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}


def prepare_run(mode, test, count, **extra):
    compose = ["docker", "compose", "-p", "cpts455", "-f", "compose/common.yml",
               "-f", f"compose/{mode}.yml"]
    client = output(*compose, "ps", "-q", "client")
    networks = json.loads(output("docker", "inspect", "-f",
                                 "{{json .NetworkSettings.Networks}}", client))
    expected_network = "cpts455_flat" if mode == "flat" else "cpts455_user"
    if set(networks) != {expected_network}:
        sys.exit(f"Client must be running on {expected_network} before collecting evidence")

    rules = None
    if mode == "segmented":
        rules = output(*compose, "exec", "-T", "fw", "nft", "-s", "list", "table", "inet", "lab")
    now = datetime.now(timezone.utc)
    meta = {
        "timestamp": now.isoformat(), "mode": mode, "test": test, "run_count": count, **extra,
        "commit": output("git", "rev-parse", "HEAD"), "input_sha256": input_hashes(),
        "runtime_description": os.getenv("LAB_ENVIRONMENT"),
        "endpoint_images": {s: output("docker", "inspect", "-f", "{{.Image}}", output(*compose, "ps", "-q", s))
                            for s in ("client", "admin", "web", "ssh", "logger")},
        "working_tree_status": output("git", "status", "--porcelain"),
        "kernel": platform.release(), "cpu": output("lscpu"),
        "docker": output("docker", "version", "--format", "{{.Server.Version}}"),
        "ruleset_sha256": hashlib.sha256(rules.encode()).hexdigest() if rules else None,
    }
    directory = Path("results/raw") / f"{now:%Y%m%dT%H%M%S%fZ}_{mode}_{test}"
    directory.mkdir(parents=True)
    (directory / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    if rules:
        (directory / "ruleset.nft").write_bytes(rules.encode())

    return compose, directory


def main(mode):
    cases = yaml.safe_load(Path("tests/cases.yaml").read_text())
    compose, directory = prepare_run(mode, "access", 1, case_count=len(cases))
    matched = True
    with (directory / "summary.csv").open("x", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["id", "policy", "source", "target", "port", "expected", "observed", "exit_code"])
        for case in cases:
            command = [*compose, "exec", "-T", case["source"], *probe(case)]
            result = subprocess.run(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            (directory / f"{case['id']}.txt").write_text(result.stdout)
            observed = classify(result, case["probe"])
            expected = case[mode]
            writer.writerow([case.get(k, "") for k in ("id", "policy", "source", "target", "port")]
                            + [expected, observed, result.returncode])
            print(f"{case['id']}: expected {expected}, observed {observed}")
            matched &= observed == expected
    # The central log lives on a volume removed by the next mode switch.
    with (directory / "central.log").open("x") as log:
        capture = subprocess.run(
            [*compose, "exec", "-T", "logger", "cat", "/var/log/lab/events.log"],
            stdout=log,
        )
    if capture.returncode:
        print("Could not collect the central log", file=sys.stderr)
        matched = False
    print(directory)
    return 0 if matched else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("flat", "segmented"))
    try:
        sys.exit(main(parser.parse_args().mode))
    except (FileNotFoundError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
