#!/usr/bin/env python3
"""Performance measurements for the flat vs. segmented comparison.

Measures the client -> web path, which is the main allowed flow in both modes:

  ping   ICMP round-trip latency                       (rtt_ms)
  curl   TCP connect time, TLS handshake time,         (tcp_connect_ms,
         HTTPS time-to-first-byte and total time        tls_handshake_ms,
         for a fresh HTTPS request with CA validation   https_ttfb_ms,
                                                        https_total_ms)
  iperf3 TCP throughput                                 (throughput_mbps,
                                                         retransmits)

Tools run inside client and web. A temporary iperf3 server binds the web
port for this run and exits during cleanup. Both modes reuse the same images.

Sampling and evidence:
  * The first --warmup iterations of every tool are recorded with
    phase=warmup and excluded from analysis; --runs measured iterations follow.
  * Every failure is recorded as a failure with its reason. Nothing is
    estimated or filled in.
  * Raw tool output is saved untouched next to the CSV and meta.json.

Run from the repo root (or through scripts/run_perf.sh / make test-perf).
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path

from run_access_tests import input_hashes

REPO = Path(__file__).resolve().parents[1]
LAB_SERVICES = ["client", "admin", "web", "ssh", "logger"]

# Addresses match the two Compose topologies.
ADDRS = {
    "flat": {"client": "10.10.0.10", "web": "10.10.0.30"},
    "segmented": {"client": "10.10.10.10", "web": "10.10.20.10"},
}

CSV_FIELDS = ["mode", "tool", "metric", "phase", "run", "value", "unit", "status", "detail"]


# ---------------------------------------------------------------- utilities


class RunLog:
    """Timestamped log of every command this run executes and its outcome."""

    def __init__(self, path: Path):
        self.f = path.open("a", encoding="utf-8")

    def write(self, msg: str) -> None:
        stamp = dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")
        self.f.write(f"{stamp} {msg}\n")
        self.f.flush()

    def close(self) -> None:
        self.f.close()


LOG: RunLog | None = None


def sh(cmd: list[str], timeout: float = 60, log: bool = True) -> subprocess.CompletedProcess:
    """Run a host command. A host-side timeout is reported as rc 124."""
    if LOG and log:
        LOG.write("$ " + " ".join(cmd))
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        err = e.stderr.decode() if isinstance(e.stderr, bytes) else (e.stderr or "")
        p = subprocess.CompletedProcess(cmd, 124, out, err + "\n[host-side timeout]")
    if LOG and log:
        LOG.write(f"  rc={p.returncode}")
    return p


def find_container(service: str) -> str | None:
    """Container id for a compose service, whatever the compose project name."""
    p = sh(["docker", "ps", "-q", "--filter", "label=com.docker.compose.project=cpts455",
            "--filter", f"label=com.docker.compose.service={service}"], log=False)
    p.check_returncode()
    ids = p.stdout.split()
    if len(ids) > 1:
        sys.exit(f"More than one running container for service '{service}'. Run 'make down' first.")
    return ids[0] if ids else None


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def classify_failure(rc: int, text: str) -> str:
    """Timeout (packet dropped) vs. refused (packet rejected / no listener).

    The return code helps distinguish whether the firewall or the service
    stopped the connection, so it is recorded for every failure.
    """
    t = text.lower()
    if rc == 124 or "timed out" in t or "timeout" in t or "operation timed out" in t:
        return "timeout"
    if "refused" in t:
        return "refused"
    if "no route" in t or "unreachable" in t:
        return "unreachable"
    if "certificate" in t or "ssl" in t:
        return "tls_error"
    return f"error_rc{rc}"


# ---------------------------------------------------------------- metadata


def git_info() -> dict:
    def g(*args: str) -> str:
        p = sh(["git", "-C", str(REPO), *args], log=False)
        return p.stdout.strip() if p.returncode == 0 else ""

    return {
        "commit": g("rev-parse", "HEAD") or None,
        "branch": g("rev-parse", "--abbrev-ref", "HEAD") or None,
        "dirty": bool(g("status", "--porcelain")),
        "status": g("status", "--porcelain"),
    }


def host_info() -> dict:
    fmt = "{{.ServerVersion}}|{{.KernelVersion}}|{{.NCPU}}|{{.MemTotal}}|{{.OperatingSystem}}"
    parts = sh(["docker", "info", "--format", fmt], log=False).stdout.strip().split("|")
    parts += [""] * (5 - len(parts))
    others = sh(["docker", "ps", "--format", "{{.Names}}"], log=False).stdout.split()
    return {
        "docker_version": parts[0],
        "docker_kernel": parts[1],
        "docker_ncpu": parts[2],
        "docker_mem_bytes": parts[3],
        "docker_os": parts[4],
        "host_os": platform.platform(),
        "host_machine": platform.machine(),
        "host_processor": platform.processor(),
        "host_cpu_count": os.cpu_count(),
        "python": platform.python_version(),
        "running_containers": others,
    }


def container_images(ids: dict[str, str]) -> dict[str, str]:
    out = {}
    for svc, cid in ids.items():
        p = sh(["docker", "inspect", "--format", "{{.Image}}", cid], log=False)
        out[svc] = p.stdout.strip()
    return out


def tool_versions(client_id: str) -> dict:
    def first_line(*cmd: str) -> str:
        p = sh(["docker", "exec", client_id, *cmd], log=False)
        return ((p.stdout or p.stderr).strip().splitlines() or [""])[0]

    return {
        "iperf3": first_line("iperf3", "--version"),
        "curl": first_line("curl", "--version"),
        "ping": first_line("ping", "-V"),
    }


def in_client(client_id: str, *args: str, timeout: float = 30) -> subprocess.CompletedProcess:
    return sh(["docker", "exec", client_id, *args], timeout=timeout)


# ---------------------------------------------------------------- measurements

PING_LINE = re.compile(r"icmp_seq=(\d+).*?time=([\d.]+)\s*ms")


def parse_ping(text: str, warmup: int, runs: int) -> list[dict]:
    """One row per echo request; requests with no reply are recorded as lost."""
    replies = {}
    for m in PING_LINE.finditer(text):
        replies.setdefault(int(m.group(1)), float(m.group(2)))
    rows = []
    for seq in range(1, warmup + runs + 1):
        phase = "warmup" if seq <= warmup else "measured"
        run = seq if phase == "warmup" else seq - warmup
        if seq in replies:
            rows.append(dict(tool="ping", metric="rtt_ms", phase=phase, run=run,
                             value=replies[seq], unit="ms", status="ok", detail=""))
        else:
            rows.append(dict(tool="ping", metric="rtt_ms", phase=phase, run=run,
                             value="", unit="ms", status="fail", detail="lost"))
    return rows


def measure_ping(client_id: str, raw: Path, web_ip: str, warmup: int, runs: int) -> list[dict]:
    count = warmup + runs
    p = in_client(client_id, "ping", "-n", "-c", str(count), "-i", "0.2", "-W", "2", web_ip,
                  timeout=count * 2.5 + 15)
    (raw / "ping.txt").write_text(f"# rc={p.returncode}\n{p.stdout}\n# stderr\n{p.stderr}", encoding="utf-8")
    return parse_ping(p.stdout, warmup, runs)


CURL_FMT = "%{http_code} %{time_connect} %{time_appconnect} %{time_starttransfer} %{time_total}"


def parse_curl(line: str) -> dict | None:
    parts = line.split()
    if len(parts) != 5:
        return None
    code, connect, appconnect, ttfb, total = parts
    if code != "200":
        return None
    try:
        c, a, f, t = (float(x) * 1000 for x in (connect, appconnect, ttfb, total))
    except ValueError:
        return None
    return {
        "http_code": code,
        "tcp_connect_ms": c,
        "tls_handshake_ms": a - c,
        "https_ttfb_ms": f,
        "https_total_ms": t,
    }


CURL_METRICS = ["tcp_connect_ms", "tls_handshake_ms", "https_ttfb_ms", "https_total_ms"]


def measure_curl(client_id: str, raw: Path, web_ip: str, warmup: int, runs: int, have_ca: bool) -> list[dict]:
    rows = []
    with (raw / "curl.txt").open("w", encoding="utf-8") as f:
        f.write(f"# format: {CURL_FMT}\n")
        for i in range(1, warmup + runs + 1):
            phase = "warmup" if i <= warmup else "measured"
            run = i if phase == "warmup" else i - warmup
            if not have_ca:
                rows += [dict(tool="curl", metric=m, phase=phase, run=run, value="", unit="ms",
                              status="fail", detail="no_ca_cert") for m in CURL_METRICS]
                continue
            # A new curl process per run = a fresh TCP + TLS connection every time.
            # --resolve maps the certificate name "web" to the mode's address, so
            # curl validates the server certificate against the lab CA.
            p = in_client(client_id, "curl", "--noproxy", "*", "--fail", "-sS", "-o", "/dev/null", "--cacert", "/run/tls/ca.pem",
                          "--resolve", f"web:443:{web_ip}", "--connect-timeout", "3",
                          "--max-time", "10", "-w", CURL_FMT, "https://web/", timeout=20)
            f.write(f"[{phase} {run}] rc={p.returncode} out={p.stdout.strip()!r} err={p.stderr.strip()!r}\n")
            parsed = parse_curl(p.stdout.strip()) if p.returncode == 0 else None
            if parsed is None:
                reason = classify_failure(p.returncode, p.stderr)
                rows += [dict(tool="curl", metric=m, phase=phase, run=run, value="", unit="ms",
                              status="fail", detail=reason) for m in CURL_METRICS]
                continue
            for m in CURL_METRICS:
                rows.append(dict(tool="curl", metric=m, phase=phase, run=run,
                                 value=round(parsed[m], 3), unit="ms", status="ok",
                                 detail=f"http_{parsed['http_code']}"))
    return rows


def parse_iperf(text: str) -> tuple[float, int | None] | str:
    """(Mbit/s received, retransmits) or a failure reason string."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return "no_json_output"
    if data.get("error"):
        return classify_failure(1, data["error"])
    try:
        end = data["end"]
        mbps = end["sum_received"]["bits_per_second"] / 1e6
        retr = end["sum_sent"].get("retransmits")
    except (KeyError, TypeError):
        return "missing_summary"
    return mbps, retr


def measure_iperf(client_id: str, raw: Path, web_ip: str, warmup: int, runs: int, secs: int, port: int) -> list[dict]:
    rows = []
    d = raw / "iperf3"
    d.mkdir(exist_ok=True)
    for i in range(1, warmup + runs + 1):
        phase = "warmup" if i <= warmup else "measured"
        run = i if phase == "warmup" else i - warmup
        p = in_client(client_id, "iperf3", "-c", web_ip, "-p", str(port), "-t", str(secs), "-J",
                      "--connect-timeout", "3000", timeout=secs + 20)
        (d / f"{phase}_{run:03d}.json").write_text(p.stdout or "", encoding="utf-8")
        if p.stderr.strip():
            (d / f"{phase}_{run:03d}.stderr.txt").write_text(p.stderr, encoding="utf-8")
        result = parse_iperf(p.stdout) if p.stdout.strip() and p.returncode == 0 else classify_failure(p.returncode, p.stderr + p.stdout)
        if isinstance(result, str):
            for m, unit in (("throughput_mbps", "Mbit/s"), ("retransmits", "count")):
                rows.append(dict(tool="iperf3", metric=m, phase=phase, run=run, value="",
                                 unit=unit, status="fail", detail=result))
            continue
        mbps, retr = result
        rows.append(dict(tool="iperf3", metric="throughput_mbps", phase=phase, run=run,
                         value=round(mbps, 3), unit="Mbit/s", status="ok", detail=""))
        rows.append(dict(tool="iperf3", metric="retransmits", phase=phase, run=run,
                         value=retr, unit="count", status="ok" if retr is not None else "fail",
                         detail="" if retr is not None else "missing_retransmits"))
    return rows


# ---------------------------------------------------------------- main


def main() -> int:
    global LOG
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["flat", "segmented"])
    ap.add_argument("--runs", type=int, default=30, help="measured iterations per tool (>=30 for the report)")
    ap.add_argument("--warmup", type=int, default=3, help="warm-up iterations per tool, recorded but excluded")
    ap.add_argument("--iperf-time", type=int, default=5, help="seconds per iperf3 run")
    ap.add_argument("--iperf-port", type=int, default=5201, help="iperf3 server port on web")
    ap.add_argument("--tools", default="ping,curl,iperf3", help="comma list of tools to run")
    args = ap.parse_args()

    tools = [t.strip() for t in args.tools.split(",") if t.strip()]
    unknown = set(tools) - {"ping", "curl", "iperf3"}
    if unknown:
        sys.exit(f"Unknown tool(s): {', '.join(sorted(unknown))}")
    if args.runs < 30 or args.warmup < 1 or args.iperf_time < 1 or not tools:
        ap.error("select at least one tool, one warm-up, 30 measured runs and a positive duration")

    # The running lab must match the requested mode, or the run means nothing.
    ids = {s: find_container(s) for s in LAB_SERVICES}
    missing = [s for s, c in ids.items() if not c]
    if missing:
        sys.exit(f"Lab is not up (missing: {', '.join(missing)}). Run 'make flat-up' or 'make seg-up'.")
    fw_id = find_container("fw")
    actual = "segmented" if fw_id else "flat"
    if actual != args.mode:
        sys.exit(f"Requested {args.mode} but the running lab is {actual}. Run 'make down' first.")

    if not 1 <= args.iperf_port <= 65535:
        ap.error("iperf port must be 1..65535")
    have_ca = in_client(ids["client"], "test", "-s", "/run/tls/ca.pem").returncode == 0

    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    run_dir = REPO / "results" / "raw" / f"{stamp}_{args.mode}_perf"
    raw = run_dir / "raw"
    raw.mkdir(parents=True)
    LOG = RunLog(run_dir / "run.log")
    LOG.write(f"perf run start mode={args.mode} runs={args.runs} warmup={args.warmup} tools={tools}")

    ruleset_hash = None
    if fw_id:
        p = sh(["docker", "exec", fw_id, "nft", "-s", "list", "table", "inet", "lab"])
        p.check_returncode()
        (raw / "ruleset.nft").write_text(p.stdout, encoding="utf-8")
        ruleset_hash = sha256_text(p.stdout)

    addrs = ADDRS[args.mode]
    meta = {
        "test": "perf",
        "mode": args.mode,
        "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
        "completed": False,
        "path": {"src": "client", "dst": "web", **addrs},
        "warmup": args.warmup,
        "run_count": args.runs,
        "tools": tools,
        "iperf_time_s": args.iperf_time,
        "iperf_port": args.iperf_port,
        "git": git_info(), "input_sha256": input_hashes(),
        "runtime_description": os.getenv("LAB_ENVIRONMENT"),
        "host": host_info(),
        "lab_images": container_images({**{s: c for s, c in ids.items() if c}, **({"fw": fw_id} if fw_id else {})}),
        "ca_cert": "/run/tls/ca.pem" if have_ca else None,
        "nft_ruleset_sha256": ruleset_hash,
    }
    meta_path = run_dir / "meta.json"
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    rows: list[dict] = []
    server_dir = "/tmp/iperf-" + uuid.uuid4().hex
    server_pid = None
    try:
        meta["tool_versions"] = tool_versions(ids["client"])
        if "ping" in tools:
            print("ping ...")
            rows += measure_ping(ids["client"], raw, addrs["web"], args.warmup, args.runs)
        if "curl" in tools:
            print("curl (TCP connect / TLS / HTTPS timing) ...")
            rows += measure_curl(ids["client"], raw, addrs["web"], args.warmup, args.runs, have_ca)
        if "iperf3" in tools:
            print(f"iperf3 ({args.warmup + args.runs} x {args.iperf_time}s) ...")
            # A foreground server writes its own PID before exec. Only stop that process.
            sh(["docker", "exec", ids["web"], "mkdir", "-m", "700", server_dir]).check_returncode()
            sh(["docker", "exec", "-d", ids["web"], "sh", "-c",
                'echo $$ > "$1/pid"; exec iperf3 -s -p "$2" > "$1/server.log" 2>&1',
                "sh", server_dir, str(args.iperf_port)]).check_returncode()
            for _ in range(50):
                pid = sh(["docker", "exec", ids["web"], "cat", server_dir + "/pid"])
                if pid.returncode == 0 and pid.stdout.strip().isdigit():
                    server_pid = pid.stdout.strip()
                    listening = sh(["docker", "exec", ids["web"], "ss", "-Hltnp", f"sport = :{args.iperf_port}"])
                    if f"pid={server_pid}," in listening.stdout:
                        break
                time.sleep(0.1)
            else:
                sys.exit("iperf3 did not bind its port; inspect raw/iperf3_server.log")
            rows += measure_iperf(ids["client"], raw, addrs["web"], args.warmup, args.runs, args.iperf_time, args.iperf_port)
        meta["completed"] = True
    except KeyboardInterrupt:
        LOG.write("interrupted by user")
        print("Interrupted; partial results are kept and meta.json says completed=false.")
    finally:
        if server_pid:
            sh(["docker", "exec", ids["web"], "sh", "-c",
                'test "$(cat /proc/$1/comm 2>/dev/null)" != iperf3 || kill -TERM "$1"',
                "sh", server_pid]).check_returncode()
        if "iperf3" in tools:
            p = sh(["docker", "exec", ids["web"], "cat", server_dir + "/server.log"])
            (raw / "iperf3_server.log").write_text(p.stdout + p.stderr, encoding="utf-8")
            sh(["docker", "exec", ids["web"], "rm", "-rf", server_dir])
        with (run_dir / "summary.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
            w.writeheader()
            for r in rows:
                w.writerow({"mode": args.mode, **r})
        meta["finished"] = dt.datetime.now(dt.timezone.utc).isoformat()
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        LOG.write(f"perf run end completed={meta['completed']}")
        LOG.close()

    measured = [r for r in rows if r["phase"] == "measured"]
    failed = [r for r in measured if r["status"] != "ok"]
    print(f"\nWrote {run_dir.relative_to(REPO)}")
    print(f"  measured samples: {len(measured)}, failed: {len(failed)}")
    for metric in sorted({r["metric"] for r in failed}):
        reasons = sorted({r["detail"] for r in failed if r["metric"] == metric})
        print(f"  FAILED {metric}: {', '.join(reasons)}")
    return 0 if meta["completed"] and not failed else 1


if __name__ == "__main__":
    sys.exit(main())
