# Performance measurements and analysis

How to measure the flat and segmented networks and turn the raw output into
tables and graphs.

## What is measured

Every measurement runs on the **client → web** path, which is allowed in both
modes, so the same traffic is compared with and without the firewall in the
path.

| Tool | Metric | What it shows |
|---|---|---|
| `ping` | `rtt_ms` | ICMP round-trip latency |
| `curl` | `tcp_connect_ms` | time to finish the TCP handshake |
| `curl` | `tls_handshake_ms` | time for the TLS handshake (certificate validated against the lab CA, never `-k`) |
| `curl` | `https_ttfb_ms` | time until the first byte of the HTTPS response |
| `curl` | `https_total_ms` | total time for one HTTPS request on a new connection |
| `iperf3` | `throughput_mbps` | TCP throughput, client → web |
| `iperf3` | `retransmits` | TCP retransmissions during each iperf3 run |

Each tool does 3 warm-up iterations (recorded, then left out of the stats)
followed by 30 measured ones. The report uses the **median and p95**.

## How the tools reach the lab

The client image includes ping, curl and iperf3. The web image includes iperf3. The runner starts a temporary iperf3 listener inside web, verifies that the listener belongs to this run and stops it during cleanup. The same endpoint images and resource settings run in both conditions.

## Requirements

- Docker with the compose plugin
- Python 3.10+ on the host
- For graphs: `pip install -r analysis/requirements.txt` (matplotlib). The
  tables are produced without it.
- `make keys` already run, because curl needs the lab CA certificate

`make build` builds both endpoint images before either experiment. The lab containers themselves stay offline.

## Running

```bash
make down
```

```bash
make flat-up
```

```bash
make test-perf MODE=flat
```

```bash
make down
```

```bash
make seg-up
```

```bash
make test-perf MODE=segmented
```

```bash
make analyze
```

Options (all have defaults): `RUNS=30 WARMUP=3 IPERF_TIME=5 IPERF_PORT=5201
TOOLS=ping,curl,iperf3`. One full run takes about 4 minutes, almost all of it
iperf3 (33 × 5 s).

Don't run anything heavy on the host during a perf run. `meta.json` records
the other running containers so this can be checked afterward.

## Output: the experiment log

Each run creates `results/raw/<UTC timestamp>_<mode>_perf/`:

| File | Contents |
|---|---|
| `meta.json` | git commit, branch, dirty flag, mode, timestamps, warm-up/run counts, Docker/kernel/CPU/memory, image ids, tool versions, nftables ruleset hash, other running containers, `completed` |
| `run.log` | measurement commands with timestamps and exit codes |
| `summary.csv` | one row per sample: `mode, tool, metric, phase, run, value, unit, status, detail` |
| `raw/ping.txt` | untouched ping output |
| `raw/curl.txt` | untouched curl output for every iteration |
| `raw/iperf3/*.json` | untouched iperf3 JSON for every iteration |
| `raw/iperf3_server.log` | iperf3 server output |
| `raw/ruleset.nft` | the firewall ruleset at the time of the run (segmented only) |

Failed samples are kept with `status=fail`. `detail` says why: `timeout`
(dropped, so probably the firewall), `refused` (rejected, or no service
listening), `lost` (ping reply missing), `tls_error`, etc. Nothing is
estimated or filled in. An interrupted run keeps its partial data and has
`"completed": false`.

Never edit or delete anything in `results/raw/`.

## Output: tables and graphs

`make analyze` reads `results/raw/` and writes `results/processed/`, which can
always be deleted and regenerated:

| File | Contents |
|---|---|
| `experiment_index.csv` | every run directory in `results/raw` (access, failure, capture and perf): time, mode, test, commit, completed |
| `perf_stats.csv` | per perf run and metric: n, failed, median, p95, mean, stdev, min, max |
| `perf_comparison.csv` / `.md` | flat vs. segmented side by side, with the median difference and % difference |
| `perf_<metric>.png` | box plot per metric (box = IQR, line = median, whiskers = p5–p95) |

The comparison uses the latest **completed** perf run of each mode and checks that endpoint images, tool versions, run parameters and recorded host configuration match. To pick
specific runs:

```bash
python3 analysis/analyze.py --flat <run_dir> --segmented <run_dir>
```

Percentiles use linear interpolation between closest ranks, the same as
numpy's default and Excel's `PERCENTILE.INC`, so they can be checked by hand.

## Measurement permissions

P07 permits client-to-web ICMP echo. P08 permits TCP 5201 between those same two hosts. The iperf3 listener runs only for the measurement session. A TCP refusal before that session is consistent with reaching the closed port. P01 carries the verified HTTPS requests. Use the same endpoint and measurement images for both runs and keep the host idle.

Both modes use TLS and key-only SSH. The performance difference measures the combined effect of routing and filtering on these paths. The curl timer also records the TLS handshake within each request. Isolating the effect of enabling encryption or SSH authentication would require a different experimental control.
