# CptS 455 segmentation lab

Darron Li, Jackson Lusk and Kellam Adams

The flat and segmented modes use the same five endpoint images, keys and service configurations. Only segmented mode adds the three-interface firewall. Each mode uses internal Docker bridges with no published ports.

## Project evidence

| Item | Where to find it |
|---|---|
| Policy objectives and actual outcomes | [Access comparison](results/processed/access_comparison.csv), [outcome rates](results/processed/access_rates.csv) and [central denial-log coverage](results/processed/deny_log_coverage.csv) |
| Latency, HTTPS and throughput | [Median and p95 comparison](results/processed/perf_comparison.md) and [measured figures](results/processed/) |
| Live demonstration | [Recorded backup](docs/demo.webm) and [demo procedure](docs/demo.md) |
| Submission materials | [Project report (PDF)](docs/project-report.pdf), [final presentation (PDF)](CPTS%20455%20Final%20Presentation.pptx-1.pdf), and [deliverable audit](docs/deliverables.md) |

## Run locally

Use a local, rootful Linux Docker Engine 28+ with Compose 2.36+ and kernel nftables, connection tracking and NFLOG support. Install GNU Make, Bash, OpenSSL, ssh-keygen, iproute2, util-linux, Python 3.10+ and PyYAML. Initial image builds need Debian registry and package access. Test hosts run on isolated networks. The segmented startup uses sudo for namespace-local route setup when run as a regular user.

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

Install `analysis/requirements.txt` in a Python environment with PyYAML and run `make analyze PYTHON=/path/to/python` to regenerate the tables and figures. Each historical run keeps its original expectations, including policy differences across the branches. See the [performance methodology](docs/performance.md), [deliverable audit](docs/deliverables.md) and [demo procedure](docs/demo.md).
