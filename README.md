# CptS 455 segmentation lab

Darron Li, Jackson Lusk and Kellam Adams

The flat and segmented modes use the same five endpoint images, keys and service configurations. Only segmented mode adds the three-interface firewall. Each mode uses internal Docker bridges with no published ports.

## Submission contents

| Requirement | Where to find it |
|---|---|
| Final project report (PDF) | [report/project-report.pdf](report/project-report.pdf), with its [Word source](report/project-report.docx) |
| Final presentation slides | [slides/final-presentation.pdf](slides/final-presentation.pdf) |
| Code, scripts and configuration | [`compose/`](compose/), [`fw/`](fw/), [`hosts/`](hosts/), [`policy/`](policy/), [`tests/`](tests/), [`scripts/`](scripts/), [`analysis/`](analysis/), [`Makefile`](Makefile) and [`mk/`](mk/). The analysis is plain Python scripts; there are no notebooks. |
| README with setup, dependencies, execution and expected output | This file: [Dependencies](#dependencies), [Run locally](#run-locally), [Collect the final evidence](#collect-the-final-evidence) and [Expected output](#expected-output) |
| Diagrams | [Segmented network](diagrams/segmented-network.pdf) and [flat baseline](diagrams/flat-baseline.pdf) |
| Experiment logs and sanitized packet captures | [`results/raw/`](results/raw/), with one directory per run. The header-only captures are under each `*_capture/pcap/` directory. |
| Datasets, tables and graphs | [`results/processed/`](results/processed/), regenerated from `results/raw/` by `make analyze` |
| Demonstration | [Recorded demo](demo/demo.webm) and [live demo procedure](demo/demo.md) |
| Other documentation | [Performance methodology](docs/performance.md), [deliverable audit](docs/deliverables.md) and [course guidelines](docs/course-guidelines.pdf) |

## Repository layout

```
report/       final report (PDF and Word source) and its markdown draft
slides/       final presentation (PDF) and the working draft (PPTX)
diagrams/     team-drawn segmented and flat network diagrams
demo/         recorded demo and live demo procedure
docs/         performance methodology, deliverable audit, course guidelines
compose/      Docker Compose files for flat and segmented modes, plus route setup
fw/           firewall image: nftables policy, ulogd NFLOG forwarding
hosts/        per-host images and service configs (nginx, sshd, rsyslog)
policy/       matrix.yaml, the allowed and denied flows each rule and test traces to
tests/        cases.yaml, the access probes with expected outcomes per mode
scripts/      access, performance, failure and capture runners; key generation
analysis/     scripts that turn results/raw into results/processed
results/raw/        untouched output of every run
results/processed/  tables and graphs derived from results/raw
```

## Project evidence at a glance

| Item | Where to find it |
|---|---|
| Policy objectives and actual outcomes | [Access comparison](results/processed/access_comparison.csv), [outcome rates](results/processed/access_rates.csv) and [central denial-log coverage](results/processed/deny_log_coverage.csv) |
| Latency, HTTPS and throughput | [Median and p95 comparison](results/processed/perf_comparison.md) and [measured figures](results/processed/) |
| Live demonstration | [Recorded backup](demo/demo.webm) and [demo procedure](demo/demo.md) |
| Submission materials | [Project report (PDF)](report/project-report.pdf), [final presentation (PDF)](slides/final-presentation.pdf), and [deliverable audit](docs/deliverables.md) |

## Dependencies

- Linux host with a local, rootful Docker Engine 28+ and Docker Compose 2.36+
- Kernel support for nftables, connection tracking and NFLOG
- GNU Make, Bash, OpenSSL, ssh-keygen, iproute2 and util-linux
- Python 3.10+ with PyYAML for the test runners
- For `make analyze`: the packages in [`analysis/requirements.txt`](analysis/requirements.txt) (`pip install -r analysis/requirements.txt`)

Initial image builds need Debian registry and package access. After that, the test hosts run on isolated networks with no external access. The segmented startup uses sudo for namespace-local route setup when run as a regular user.

## Run locally

Run from the repository root. Run the access tests before teardown so the runner can save the central log from the project volume.

```sh
make keys
make build
make down && make seg-up
make test-access MODE=segmented
docker compose -p cpts455 -f compose/common.yml -f compose/segmented.yml exec logger tail /var/log/lab/events.log
make down && make flat-up
make test-access MODE=flat
make down
```

Build once before each comparison and repeat `make build` after changing image inputs. Both startup targets reuse the built endpoint images across modes.

If PyYAML belongs to a different Python installation, set `PYTHON=/path/to/python` when running the access tests. The runner writes one new directory under `results/raw/` with per-case tool output, a CSV, host metadata and a snapshot of the central log. A mismatch returns a failing exit status. Collect the log around a denied connection and correlate the source, destination and port with its test case.

## Addresses and measurement points for the team diagram

| Host | Flat address | Segmented address | Role |
| --- | --- | --- | --- |
| client | 10.10.0.10 | 10.10.10.10 | Initiates verified HTTPS requests and access probes |
| admin | 10.10.0.20 | 10.10.10.20 | Initiates key-authenticated SSH |
| web | 10.10.0.30 | 10.10.20.10 | nginx, TCP 443 |
| ssh | 10.10.0.40 | 10.10.20.20 | OpenSSH, TCP 22 |
| logger | 10.10.0.50 | 10.10.30.10 | rsyslog, TCP 514 |

Each subnet is a /24. In segmented mode, the endpoint default routes use the firewall's .1 address on the local bridge. Docker IPAM reserves .254. The router has no uplink. Same-zone traffic stays on its bridge, including client-to-admin and web-to-ssh traffic. The firewall therefore enforces inter-zone policy only for traffic that traverses it. Client and admin have no listening services.

For the team's hand-drawn diagram, mark the flat bridge and its five hosts, then the three segmented bridges and their firewall interfaces. Label the client and admin as request measurement points. On the firewall, packet captures on `fw-user`, `fw-server` and `fw-mgmt` show ingress and egress. The logger records nginx requests, SSH authentication events and `ZT-DENY` packet records. Label permitted flows using the matrix IDs and mark the default-deny decision at the router.

## Policy and services

The allowlist is in `policy/matrix.yaml`. The router validates and atomically installs `fw/nftables.conf` before the endpoint routes are set. P01 permits client HTTPS, P02 permits admin SSH, P03 and P04 permit centralized TCP syslog from the services and firewall. P00 permits replies and P05 permits router loopback. P07 and P08 allow only client-to-web ICMP echo and TCP 5201 for measurement. P06 sends other firewall traffic to NFLOG group 0 before dropping it. ulogd formats these records for the local rsyslog forwarder. The access cases include both a denied connection to a listening service and a closed client port that should refuse connections in flat mode.

nginx serves TLS 1.2 and 1.3. The lab CA signs a web certificate with the service name and both web addresses. The client verifies it with `/run/tls/ca.pem`. Only admin receives the SSH login key. The SSH server accepts public-key authentication for the unprivileged lab account. Generated credentials stay in the ignored secrets directory and are reused across modes. Store that directory privately. Regenerate an expired set by moving the directory aside with the lab down and running `make keys`.

Use the Make targets for startup. Re-run `make seg-up` after recreating a segmented endpoint to restore its route. To inspect the live firewall or routes, use `docker compose -p cpts455 -f compose/common.yml -f compose/segmented.yml exec fw nft list table inet lab` or change the final command to `exec client ip route`.

## Collect the final evidence

Run each target separately and keep the path printed by the runner. Each access run includes the same-zone isolation objectives D03 and D09. Inspect every mismatch in its CSV before moving on. An endpoint refusal shows the host answered a TCP probe. An SSH denial shows that the SSH server answered and rejected a credential. A timeout needs a matching firewall log or capture to attribute it to filtering.

| With the segmented lab running | Evidence to retain |
|---|---|
| `make test-access MODE=segmented` | Outcomes from the fixed client, admin and service probes, ruleset and central log |
| `make capture-flows` | Header-only captures on all three router interfaces, flow timestamps and central log |
| `make test-fail` | Invalid-key rejection, service behavior and queued markers across a logger outage, and verified HTTPS recovery after restoring P01 |
| `make test-perf MODE=segmented RUNS=30` | Raw ping, curl and iperf3 measurements with warm-ups labeled |

Then run `make down`, `make flat-up`, `make test-access MODE=flat`, `make test-perf MODE=flat RUNS=30`, and `make down`. Run one suite at a time. Run performance measurements on an idle host. Build the shared client and web images once before collecting either mode. For an ad-hoc capture, use `make capture IFACE=fw-user DURATION=30` while generating the intended traffic in a second terminal.

Install `analysis/requirements.txt` in a Python environment with PyYAML and run `make analyze PYTHON=/path/to/python` to regenerate the tables and figures. Each historical run keeps its original expectations, including policy differences across the branches. See the [performance methodology](docs/performance.md), [deliverable audit](docs/deliverables.md) and [demo procedure](demo/demo.md).

## Expected output

Each test target writes one new timestamped directory, `results/raw/<timestamp>_<mode>_<suite>/`. Every directory has a `meta.json` with the commit, mode, timestamp, run count and host details.

| Target | Terminal output | Files in the run directory |
|---|---|---|
| `make test-access MODE=...` | One line per case: `<case>: expected <outcome>, observed <outcome>`. The exit status is non-zero if any case doesn't match. | `<source>-<target>.txt` tool output per case, `summary.csv` (`id, policy, source, target, port, expected, observed, exit_code`), `central.log` and, in segmented mode, `ruleset.nft` |
| `make test-perf MODE=... RUNS=30` | Progress for ping, curl and iperf3, then `Wrote results/raw/...` with the measured and failed sample counts | `raw/ping.txt`, `raw/curl.txt`, `raw/iperf3/` JSON, `raw/iperf3_server.log`, `run.log` and `summary.csv`. An interrupted run keeps partial results and sets `completed=false` in `meta.json`. |
| `make test-fail` | One line per scenario step: `<scenario> <step>: expected <outcome>, observed <outcome>`, plus the restore-to-first-HTTPS time | `results.csv`, `commands.log`, `central.log` and `ruleset.nft` |
| `make capture-flows` | Capture progress per flow | `pcap/` with a header-only `.pcap` and `.tcpdump.txt` per firewall interface, `flows.csv`, `summary.csv`, per-flow `.txt` output and `central.log` |
| `make analyze` | The number of runs indexed, the perf runs compared and the figures written | In `results/processed/`: `experiment_index.csv`, the `access_*.csv` tables and `access_comparison.png`, plus `perf_stats.csv`, `perf_comparison.csv`, `perf_comparison.md` and one `perf_<metric>.png` per metric |
