# Submission audit

The [final project guidelines](../Final%20Project%20Guidelines.pdf) list the package requirements on page 4 and the report structure on pages 4–5. The [team proposal](../455%20PROJECT.md) also lists the promised supporting materials.

| Proposal item | Verified artifact or remaining work |
|---|---|
| Architecture diagram | Section 5 of the report includes the team’s [segmented network diagram](../Segmented%20Network%20Diagram.pdf) and [flat baseline diagram](../Flat%20Baseline%20Diagram.pdf), with both captions on page 4. |
| Topology, routing and default deny | Both Compose configurations validated. The segmented startup checked the live nftables rules and verified each endpoint's default route through its zone's .1 address. |
| HTTPS, SSH and central logging | Verified HTTPS, key-authenticated SSH and service-to-logger connectivity are covered in both [access runs](../results/processed/access_comparison.csv). The separate segmented failure run covers rejected credentials. |
| Authorized and unauthorized access, management access, server-to-client and compromised-client reachability | Both modes ran the same 14 fixed probes. Inspect [outcome counts](../results/processed/access_rates.csv), [policy mismatches](../results/processed/access_mismatches.csv) and [denial-log coverage](../results/processed/deny_log_coverage.csv). A same-zone limitation remains. |
| Failure and recovery | [Twelve observations](../results/raw/20261204T203113484005Z_segmented_failures/results.csv) cover an unauthorized key, loss and restoration of the logger, and removal and restoration of P01. The command log includes the restoration-to-probe timing. |
| Packet captures and experiment logs | [Four timestamped flows](../results/raw/20261204T203125456745Z_segmented_capture/flows.csv), [three sanitized interface captures](../results/raw/20261204T203125456745Z_segmented_capture/pcap/) and the [central log](../results/raw/20261204T203125456745Z_segmented_capture/central.log) are available for correlation. |
| Latency, TCP throughput, connection establishment, HTTPS timing and overhead | [Paired comparison](../results/processed/perf_comparison.md) and [per-run statistics](../results/processed/perf_stats.csv). The completed runs used three warm-ups plus 30 measured iterations per tool in each mode. |
| Tables and graphs | [Access comparison](../results/processed/access_comparison.png) and [performance plots and tables](../results/processed/) regenerate from raw observations using `make analyze`. |
| Setup and reproduction | [README](../README.md), [measurement protocol](performance.md) and [run index](../results/processed/experiment_index.csv). The integrated runs record input hashes, image IDs, host details and the runtime environment. |
| Final report and slides | [Project report (PDF)](project-report.pdf), and [final presentation (PDF)](../CPTS%20455%20Final%20Presentation.pptx-1.pdf). The report incorporates the team’s findings and proposed follow-up experiments from slides 4–8. |
| Technical demonstration | [Recorded segmented demo](demo.webm) and [live flat/segmented demo procedure](demo.md). |
| Proposal approval and November check-in | The proposal is present. Submission, approval and participation must be verified against the team's course records. |

## Integrated runs

The final comparison used Docker Engine 28.5.2 inside a private rootless Podman container. Both modes used the same five endpoint images, tool versions and measurement parameters. The team can check the actual configuration against each run's SHA-256 input manifest. Run names use UTC. The two performance runs began approximately 11 hours apart on the same machine. These timings include local scheduling and record a single session per mode.

| Test | Flat | Segmented |
|---|---|---|
| Access | [14 probes](../results/raw/20261205T072522301897Z_flat_access/) | [14 probes](../results/raw/20261204T202756915224Z_segmented_access/) |
| Performance | [30 measured iterations per tool](../results/raw/20261205T072531039006Z_flat_perf/) | [30 measured iterations per tool](../results/raw/20261204T202813669455Z_segmented_perf/) |

The segmented access command returned a mismatch for three probes. Client-to-admin TCP received a refusal, client-to-admin ping received a reply, and web-to-SSH opened a TCP connection. The first two traverse the user bridge and the third traverses the server bridge. The router cannot enforce D03 or D09 on these paths. No expectation was changed to make the tests pass. All five inter-zone probes expected to time out have matching packet tuples in the central denial log. Retransmissions produce multiple log records for one attempt.

The earlier [segmented performance attempt](../results/raw/20261204T202616034285Z_segmented_perf/) stopped before measuring because the runtime could not join a helper to an endpoint's namespace. Its metadata marks it incomplete. The final runner executes inside the endpoints. The [earlier access run](../results/raw/20261204T202559331705Z_segmented_access/) used the images from before that change.

## Historical evidence

The eight November 17 run directories belong to two independent configurations. The four directories whose timestamps end in `Z` come from `darron` at `c430d5e`. The other four come from `kellam/ssh-logging` at `34de9b2`. These revisions identify the archived files. Each run's metadata identifies its execution environment and revision. Several runs record a dirty checkout. Jackson's measurement and analysis code comes from `2a729a1`.

The historical SSH/logging policy assigned different meanings to P02–P05 and allowed admin HTTPS and client syslog. The integrated lab uses the narrower Linux policy, with P07 and P08 for client-to-web RTT and throughput. Consult each historical CSV's saved expectations before comparing runs.
