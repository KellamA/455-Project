"""Measure SSH rejection, a logger outage, and recovery after a missing HTTPS rule."""

import csv
import subprocess
import time
import uuid

from run_access_tests import classify, prepare_run, probe


def main():
    compose, directory = prepare_run("segmented", "failures", 1, scenarios=["F01", "F02", "F03"])
    matched = True
    with (directory / "commands.log").open("x") as commands, (directory / "results.csv").open("x", newline="") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(["scenario", "step", "expected", "observed", "elapsed_ms"])

        def run(args):
            print("$", *args, file=commands, flush=True)
            result = subprocess.run(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            print(result.stdout, f"rc={result.returncode}", file=commands, flush=True)
            return result

        def execute(host, *args):
            return run([*compose, "exec", "-T", host, *args])

        def check(scenario, step, expected, operation):
            nonlocal matched
            start = time.monotonic()
            observed = operation()
            elapsed = round(1000 * (time.monotonic() - start), 1)
            writer.writerow([scenario, step, expected, observed, elapsed])
            csv_file.flush()
            matched &= observed == expected
            print(f"{scenario} {step}: expected {expected}, observed {observed}")

        def access(kind, key="/run/keys/admin"):
            host, target, port = ("admin", "ssh", 22) if kind == "ssh" else ("client", "web", 443)
            args = probe(dict(probe=kind, target=target, port=port))
            if kind == "ssh":
                args[args.index("-i") + 1] = key
            return classify(execute(host, *args), kind)

        def log_count():
            return int(execute("logger", "sh", "-ec", "touch /var/log/lab/events.log && wc -l < /var/log/lab/events.log").stdout)

        def wait_for_log(start, *terms):
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                result = execute("logger", "tail", "-n", f"+{start+1}", "/var/log/lab/events.log")
                if result.returncode == 0 and any(all(term in line for term in terms) for line in result.stdout.splitlines()):
                    return "logged"
                time.sleep(1)
            return "missing"

        offset = log_count()
        scratch = execute("admin", "mktemp", "-d")
        scratch.check_returncode()
        wrong_key = scratch.stdout.strip() + "/wrong"
        try:
            execute("admin", "ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", wrong_key).check_returncode()
            check("F01", "unauthorized SSH key", "denied", lambda: access("ssh", wrong_key))
            check("F01", "SSH rejection at logger", "logged", lambda: wait_for_log(offset, "Failed publickey", "lab", "10.10.10.20"))
            check("F01", "authorized SSH key", "success", lambda: access("ssh"))
        finally:
            execute("admin", "rm", "-f", wrong_key, wrong_key + ".pub").check_returncode()
            execute("admin", "rmdir", scratch.stdout.strip()).check_returncode()

        marker = "outage-" + uuid.uuid4().hex
        offset = log_count()
        try:
            run([*compose, "stop", "logger"]).check_returncode()
            check("F02", "HTTPS during logger outage", "success", lambda: access("https"))
            check("F02", "SSH during logger outage", "success", lambda: access("ssh"))
            for host in ("web", "fw"):
                execute(host, "logger", "-t", "outage-test", f"{marker}-{host}").check_returncode()
        finally:
            run([*compose, "up", "-d", "--wait", "logger"]).check_returncode()
            run(["./compose/routes.sh", "logger"]).check_returncode()
        for host in ("web", "fw"):
            check("F02", f"queued {host} message delivered", "logged",
                  lambda: wait_for_log(offset, marker + "-" + host))
        check("F02", "HTTPS after logger restart", "success", lambda: access("https"))

        config = "/etc/nftables.conf"
        # Remove exactly the HTTPS allow from a disposable copy inside fw.
        fault = """set -eu
        test "$(grep -c 'accept comment "P01 ' /etc/nftables.conf)" -eq 1
        sed '/accept comment "P01 /d' /etc/nftables.conf > /tmp/no-https.nft
        nft -c -f /tmp/no-https.nft && nft -f /tmp/no-https.nft
        """
        offset = log_count()
        try:
            execute("fw", "sh", "-c", fault).check_returncode()
            check("F03", "HTTPS with P01 missing", "timeout", lambda: access("https"))
            check("F03", "central denial for HTTPS", "logged", lambda: wait_for_log(
                offset, "ZT-DENY ", "SRC=10.10.10.10 ", "DST=10.10.20.10 ", "DPT=443 "))
            check("F03", "independent SSH rule", "success", lambda: access("ssh"))
        finally:
            recovery_start = time.monotonic()
            execute("fw", "nft", "-c", "-f", config).check_returncode()
            execute("fw", "nft", "-f", config).check_returncode()
        check("F03", "HTTPS after restoring P01", "success", lambda: access("https"))
        print(f"F03 restore through first HTTPS probe: {(time.monotonic()-recovery_start)*1000:.1f} ms", file=commands)
        logs = execute("logger", "cat", "/var/log/lab/events.log")
        logs.check_returncode()
        (directory / "central.log").write_text(logs.stdout)
    print(directory)
    return 0 if matched else 1


if __name__ == "__main__":
    raise SystemExit(main())
