# CptS 455 segmentation lab

Darron Li, Jackson Lusk and Kellam Adams

The flat and segmented modes use the same five endpoint images, keys and service configurations. Only segmented mode adds the three-interface firewall. Each mode uses internal Docker bridges with no published ports.

## Submission guide

Start with the [final report](report/project-report.pdf) and [presentation slides](slides/final-presentation.pdf). The [AI disclosure](AI-Disclosure.pdf) and [team reflection](Team-Reflection.pdf) are separate, one-page PDFs in this folder. They also appear on pages 15 and 11 of the report, respectively. For slide 4, the [25-second local demo](demo/demo.webm) works offline even if the linked video requires access.

| Material | Files |
|---|---|
| Report and slides | [Report PDF](report/project-report.pdf) · [Editable Word source](report/project-report.docx) · [Slides PDF](slides/final-presentation.pdf) |
| Setup and execution | [Dependencies](#dependencies) · [Run locally](#run-locally) · [Collect evidence](#collect-the-final-evidence) · [Expected output](#expected-output) |
| Lab and configuration | [Makefile](Makefile) · [Performance targets](mk/perf.mk) · [Compose and routing](compose/) · [Firewall](fw/) · [Host images and services](hosts/) |
| Policy, tests and analysis | [Policy matrix](policy/matrix.yaml) · [Test cases](tests/cases.yaml) · [Runner scripts](scripts/) · [Python analysis](analysis/). The project uses scripts throughout and has no notebooks. |
| Diagrams and demonstration | [Flat baseline](diagrams/flat-baseline.pdf) · [Segmented network](diagrams/segmented-network.pdf) · [Recording](demo/demo.webm) · [Live walkthrough](demo/demo.md) |
| Supporting documentation | [Evidence by requirement](docs/deliverables.md) · [Measurement method](docs/performance.md) · [Course guidelines](docs/course-guidelines.pdf) |

## Review the results

The saved results can be reviewed without Docker. The [experiment index](results/processed/experiment_index.csv) covers all [raw runs](results/raw/), including earlier configurations and an incomplete performance run. The report uses the December runs linked below.

| Question | Evidence |
|---|---|
| Which connections succeeded? | [Flat probes](results/raw/20261205T072522301897Z_flat_access/summary.csv) · [Segmented probes](results/raw/20261204T202756915224Z_segmented_access/summary.csv) · [Comparison chart](results/processed/access_comparison.png) |
| Which drops did the firewall log? | [Denial matches](results/processed/deny_log_coverage.csv) · [Flow timestamps](results/raw/20261204T203125456745Z_segmented_capture/flows.csv) · [Central log](results/raw/20261204T203125456745Z_segmented_capture/central.log) · [Sanitized captures](results/raw/20261204T203125456745Z_segmented_capture/pcap/) |
| How did performance change? | [Median and p95 results](results/processed/perf_comparison.md) · [Flat samples](results/raw/20261205T072531039006Z_flat_perf/summary.csv) · [Segmented samples](results/raw/20261204T202813669455Z_segmented_perf/summary.csv) · [All tables and graphs](results/processed/) |
| What happened during failures? | [12 recovery checks](results/raw/20261204T203113484005Z_segmented_failures/results.csv) · [Command log](results/raw/20261204T203113484005Z_segmented_failures/commands.log) |

To regenerate the tables and figures from the saved data, run these commands from the extracted project folder with Python 3.10+, venv, pip and GNU Make. The virtual environment also supplies PyYAML for the live tests.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r analysis/requirements.txt
make analyze
```

## Dependencies

- Linux host with a local, rootful Docker Engine 28+ and Docker Compose 2.36+
- Kernel support for nftables, connection tracking and NFLOG
- Git, GNU Make, Bash, OpenSSL, ssh-keygen, iproute2 and util-linux
- Python 3.10+ with PyYAML for the test runners
- For `make analyze`: the packages in [`analysis/requirements.txt`](analysis/requirements.txt) (`pip install -r analysis/requirements.txt`)

Initial image builds need Debian registry and package access. After that, the test hosts run on isolated networks with no external access. The segmented startup uses sudo for namespace-local route setup when run as a regular user.

## Run locally

Run from the project root with the Python environment active. **For a fresh ZIP extraction only**, create a local Git snapshot before running the live tests. The access, failure and capture runners record `git rev-parse HEAD`. Skip this step in an existing Git checkout or when reviewing the saved results.

```sh
git init
git add .
git -c user.name="Lab runner" -c user.email="lab@example.invalid" commit -m "Record extracted lab inputs"
```

Run the following commands individually. In the recorded runs, flat mode matched all 14 expectations. **The segmented access test exits with a nonzero status** because three same-zone probes reach their peers over a shared bridge. Check the summary for `client-admin` (refused), `client-admin-ping` (success) and `web-ssh` (success). Investigate any other differences. Inspect the log before teardown because `make down` removes the project volumes.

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

## Addresses and measurement points

| Host | Flat address | Segmented address | Role |
| --- | --- | --- | --- |
| client | 10.10.0.10 | 10.10.10.10 | Initiates verified HTTPS requests and access probes |
| admin | 10.10.0.20 | 10.10.10.20 | Initiates key-authenticated SSH |
| web | 10.10.0.30 | 10.10.20.10 | nginx, TCP 443 |
| ssh | 10.10.0.40 | 10.10.20.20 | OpenSSH, TCP 22 |
| logger | 10.10.0.50 | 10.10.30.10 | rsyslog, TCP 514 |

Each subnet is a /24. In segmented mode, the endpoint default routes use the firewall's .1 address on the local bridge. Docker IPAM reserves .254. The router has no uplink. Same-zone traffic stays on its bridge, including client-to-admin and web-to-ssh traffic. The firewall therefore enforces inter-zone policy only for traffic that traverses it. Client and admin have no listening services.

The [flat diagram](diagrams/flat-baseline.pdf) shows the shared bridge. The [segmented diagram](diagrams/segmented-network.pdf) marks the three firewall interfaces. The client and admin initiate the requests. Captures on `fw-user`, `fw-server` and `fw-mgmt` show traffic at the router. The logger records nginx requests, SSH authentication events and `ZT-DENY` packet records.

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

Each test target writes one new timestamped directory, `results/raw/<timestamp>_<mode>_<suite>/`. Each new run includes a `meta.json` with the commit, mode, timestamp, run count and host details. With the supplied data, `make analyze` indexes 16 runs and compares 30 measured samples per metric in each mode.

| Target | Terminal output | Files in the run directory |
|---|---|---|
| `make test-access MODE=...` | One line per case: `<case>: expected <outcome>, observed <outcome>`. The exit status is non-zero if any case doesn't match. | `<case-id>.txt` tool output per case, `summary.csv` (`id, policy, source, target, port, expected, observed, exit_code`), `central.log` and, in segmented mode, `ruleset.nft` |
| `make test-perf MODE=... RUNS=30` | Progress for ping, curl and iperf3, then `Wrote results/raw/...` with the measured and failed sample counts | `raw/ping.txt`, `raw/curl.txt`, `raw/iperf3/` JSON, `raw/iperf3_server.log`, `run.log` and `summary.csv`. An interrupted run keeps partial results and sets `completed=false` in `meta.json`. |
| `make test-fail` | One line per scenario step: `<scenario> <step>: expected <outcome>, observed <outcome>`, plus the restore-to-first-HTTPS time | `results.csv`, `commands.log`, `central.log` and `ruleset.nft` |
| `make capture-flows` | Capture progress per flow | `pcap/` with a header-only `.pcap` and `.tcpdump.txt` per firewall interface, `flows.csv`, `summary.csv`, per-flow `.txt` output and `central.log` |
| `make analyze` | The number of runs indexed, the perf runs compared and the figures written | In `results/processed/`: `experiment_index.csv`, the `access_*.csv` tables and `access_comparison.png`, plus `perf_stats.csv`, `perf_comparison.csv`, `perf_comparison.md` and one `perf_<metric>.png` per metric |
