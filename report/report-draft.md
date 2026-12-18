# Evaluating Zero-Trust Network Segmentation and Least-Privilege Access Controls

Darron Li, Jackson Lusk, and Kellam Adams · CptS 455

The lab compares two arrangements of the same five hosts. One places them on a shared network. The other routes traffic between three zones through a firewall. Fixed access probes, service logs, packet captures, and client-side measurements record which paths each arrangement permits and what an authorized client experiences.

## Team members and contributions

| Member | Lead responsibility in the proposal | Work documented in the repository |
|---|---|---|
| Darron Li | Experimental design, least-privilege policy, testing, and analysis | Integrated the firewall and endpoint configurations, paired the access and performance runs, and assembled the raw evidence and comparison tables. |
| Kellam Adams | Services, authentication, and centralized logging | Configured key-only SSH and log forwarding, developed access and failure tests, and collected early captures with payload removal. |
| Jackson Lusk | Topology, segmentation, routing, and connectivity testing | Built the client-to-web performance runner and analysis for latency, HTTPS, and throughput. Added sample counts and refined throughput reporting. |

The middle column follows section 3 of the proposal. The final column draws on the project history, including commits `c304c5e` (firewall policy, hosts and services), `f5a4661` (access, performance and capture scripts), and `5505ace` (raw runs and analysis).

## Objective and motivation

How much unauthorized reachability does segmentation remove, and what does it cost an authorized client in round-trip time, connection setup, HTTPS response time, and throughput? A compromised workstation gives the question a concrete starting point. An administrator may need SSH access to a server while a regular user on the same bridge only needs the web application.

## Background and related work

NIST describes zero trust as protecting access to individual resources and requiring explicit authentication and authorization. Network location alone provides insufficient evidence of a user’s or device’s identity. The lab applies that principle at two points. The router decides whether a packet may cross a zone boundary, and the service decides whether to accept a credential. [1]

TLS allows the client to authenticate the web server and protects the HTTP exchange. SSH public-key authentication lets the server check that an authorized account key signed the authentication request. This distinction matters to the experiment because a TCP probe can establish that port 22 is reachable, while a login test can establish whether the server accepts a particular key. [2, 3]

## Final system architecture

| Component | Flat baseline | Segmented configuration |
|---|---|---|
| Client and admin | Share one bridge with all services | User zone, 10.10.10.0/24. Client initiates HTTPS and performance traffic. Admin initiates SSH. |
| Web and SSH servers | Same bridge as both clients | Server zone, 10.10.20.0/24. nginx serves HTTPS on TCP 443 and OpenSSH listens on TCP 22. |
| Logger | Receives events on the shared bridge | Management zone, 10.10.30.0/24. rsyslog receives service and firewall events on TCP 514. |
| Firewall/router | No router in the measured path | One interface per zone, each at .1. The router filters forwarded traffic and provides three capture points. |

Traffic from client to web crosses the user and server interfaces of the router. A denial on that path produces a log record that the router sends over its management interface. Client-to-admin traffic stays on the user bridge, and web-to-SSH traffic stays on the server bridge. [Host addresses and measurement points](../README.md)

## Methodology and experimental design

Both modes use the same endpoint images, services, certificates, SSH credentials, and resource settings. Fourteen fixed probes cover required services, unauthorized inter-zone paths, same-zone isolation objectives, and measurement permissions. The regular client represents the compromised-user starting point. The suite records success, refusal, and timeout separately and saves the central log before teardown. [Probe definitions](../tests/cases.yaml)

Performance measurements use only the authorized client-to-web path. For each mode, the runner records three warm-ups followed by 30 measured iterations per tool. Each HTTPS request opens a fresh connection and verifies the lab CA. Each bulk TCP transfer lasts five seconds. The analysis excludes warm-ups and reports the median, p95, sample count, and failures. A separate segmented run exercises an unauthorized SSH key, a logger outage, and temporary removal of the HTTPS allow rule. [Measurement protocol](../docs/performance.md)

## Implementation details

The segmented endpoints route nonlocal traffic through the firewall. Its forwarding chain accepts established traffic and specific new flows defined in the policy matrix. Unmatched traffic reaches a rule that logs to NFLOG group 0 and drops the packet. The ulogd process receives those records, and rsyslog forwards them to the logger. Packet capture runs on the user, server, and management interfaces. The sanitizer retains protocol headers and the original on-wire lengths. [Policy matrix](../policy/matrix.yaml) · [Firewall rules](../fw/nftables.conf) · [4]

## Tools, techniques, and standards

The recorded runs used Docker Engine 28.5.2 inside rootless Podman on one Fedora Linux host with eight logical CPUs. iputils ping measured round-trip time, curl 7.88.1 timed verified HTTPS, and iperf3 3.12 measured TCP throughput and retransmissions. nginx supported TLS 1.2 and 1.3. OpenSSH handled user authentication. Python produced the comparison tables and figures from run directories. [Run metadata](../results/raw/20261205T072531039006Z_flat_perf/meta.json) · [2, 3]

## Testing and results

**Access.** The first three rows group 12 of the 14 probes. The last two rows are individual checks of the measurement permissions. Each fraction counts the outcome named in its row. [Paired access results](../results/processed/access_comparison.csv) · [Outcome counts](../results/processed/access_rates.csv)

| Outcome counted | Flat | Segmented |
|---|---:|---:|
| Authorized service connections succeeded | 4/4 | 4/4 |
| Unauthorized inter-zone probes timed out | 0/5 | 5/5 |
| Same-zone isolation probes timed out | 0/3 | 0/3 |
| Client-to-web measurement ping replied | 1/1 | 1/1 |
| Client-to-web TCP 5201 probe received a refusal before the listener starts | 1/1 | 1/1 |

**Performance.** Each metric has 30 successful samples and zero failed samples per mode. Times are in milliseconds. Throughput is in Mbit/s. Retransmissions are counts per five-second transfer. [Paired statistics and run IDs](../results/processed/perf_comparison.md)

| Metric | Flat median | Flat p95 | Segmented median | Segmented p95 |
|---|---:|---:|---:|---:|
| Round-trip time (ms) | 0.083 | 0.112 | 0.073 | 0.099 |
| TCP connect (ms) | 0.101 | 0.203 | 0.115 | 0.240 |
| TLS handshake (ms) | 2.842 | 3.647 | 2.111 | 2.836 |
| HTTPS first byte (ms) | 3.072 | 3.909 | 2.282 | 3.123 |
| HTTPS total (ms) | 3.097 | 3.945 | 2.306 | 3.162 |
| TCP throughput (Mbit/s) | 104,940.4 | 108,545.0 | 87,990.1 | 92,623.5 |
| TCP retransmissions | 0.0 | 19.7 | 79.5 | 1,952.5 |

**Failure and recovery.** The times in the last row use different start points. The longer interval includes ruleset validation, reloading, and the first verified HTTPS probe. [Failure observations](../results/raw/20261204T203113484005Z_segmented_failures/results.csv) · [Recovery timer](../results/raw/20261204T203113484005Z_segmented_failures/commands.log)

| Scenario | Recorded observation |
|---|---|
| F01 · Unauthorized key | Rejection recorded at the SSH server and central logger. Authorized key succeeded on the same path. |
| F02 · Logger outage | HTTPS and SSH succeeded during the outage. Both marked messages, one from web and one from the firewall, appeared after restart. |
| F03 · Missing HTTPS allow | HTTPS timed out with a matching denial. SSH succeeded. After restoration, the HTTPS probe took 67.2 ms. The full restoration interval was 218.1 ms. |

## Analysis and discussion

The project’s integrated-run notes trace the three same-zone mismatches to the path each probe took.

> Client-to-admin TCP received a refusal, client-to-admin ping received a reply, and web-to-SSH opened a TCP connection. The first two traverse the user bridge and the third traverses the server bridge. The router cannot enforce D03 or D09 on these paths.

The notes also record a matching packet tuple for each of the five inter-zone timeouts. Retransmissions can produce several records for a single probe. The unit of comparison in the access table is one probe. [Integrated-run notes](../docs/deliverables.md) · [Central denial-log matches](../results/processed/deny_log_coverage.csv)

**Service access and authentication.** The demonstration pairs the client’s SSH timeout with a matching firewall record. As the team puts it on slide 4, “HTTPS and admin SSH work. Client SSH times out.” The separate invalid-key test starts on the permitted admin path. Its evidence is an SSH rejection, a corresponding authentication log entry, and a successful retry with the authorized key. The outage test records both successful service requests during the outage and delivery of the two marked messages after the logger returns. [Team presentation, slides 4 and 7](../slides/final-presentation.pdf) · [Failure observations](../results/raw/20261204T203113484005Z_segmented_failures/results.csv)

**Performance tradeoff.** Slide 6 places the short HTTPS request and bulk TCP transfer side by side. Median HTTPS time went from 3.097 ms in flat mode to 2.306 ms in segmented mode. Median throughput went from 104.9 to 88.0 Gbit/s. The team identifies two limits on interpreting that difference. Both endpoints share one physical host, and the segmented mode adds routing and filtering together. The results table includes the p95 values and retransmission counts for both sessions. [Team presentation, slides 6 and 8](../slides/final-presentation.pdf) · [Performance comparison](../results/processed/perf_comparison.md)

## Optimization and refinement

An early segmented performance run attempted to start a helper container in the client’s network namespace. The runtime returned exit code 126 before the first sample. The revised runner executes the tools inside the existing endpoints and starts a temporary iperf3 listener inside web. Both modes can then reuse the same images and path. The failed run retains its empty summary and incomplete status. With no earlier timing samples, the change can be evaluated for measurement completion only. [Original run log](../results/raw/20261204T202616034285Z_segmented_perf/run.log) · [Revised measurement protocol](../docs/performance.md)

## Challenges and resolutions

- **Selecting the forwarding path.** A bridge gateway chosen by the container runtime would change which device sees a probe. Segmented startup sets each endpoint’s default route inside its network namespace and prints the installed route. Direct peers on the same subnet still communicate over their bridge. [Route setup](../compose/routes.sh)
- **Attributing a timeout.** A client timeout alone leaves the reason ambiguous. The access suite retains per-probe output and the central log. The capture run adds timestamps and captures at three firewall interfaces so the team can trace a specific source, destination, and port. [Capture flow index](../results/raw/20261204T203125456745Z_segmented_capture/flows.csv)
- **Comparing policy revisions.** Earlier runs used different meanings for some policy IDs. The analysis retains the saved expectations for each run and identifies the integrated flat and segmented pair separately. [Run index and policy history](../docs/deliverables.md)

## Constraints and limitations

There is one performance session per mode on one physical host, with roughly eleven hours between session starts. Thirty iterations characterize variation within a session. Changes in host scheduling or load between sessions remain possible. The throughput values describe local virtual networking, and the timing comparison combines routing and filtering. Both conditions already use TLS and key-based SSH. [Run provenance](../docs/deliverables.md)

The fixed probes cover selected host, port, and protocol combinations. A successful TCP connection establishes reachability only. An SSH login requires a separate authentication test. Router captures cover traffic that reaches its interfaces. The two queued outage markers establish a narrow check on log delivery, with no sustained load or prolonged outage in that test. [Probe definitions](../tests/cases.yaml) · [Failure observations](../results/raw/20261204T203113484005Z_segmented_failures/results.csv)

## Conclusion and future work

All four authorized service checks succeeded in both modes. The segmented firewall logged and dropped all five unauthorized inter-zone probes. All three same-zone probes reached their targets. On the permitted client-to-web path, we measured lower bulk throughput and a shorter median HTTPS request time in the segmented session. [Team presentation, slides 5–6](../slides/final-presentation.pdf) · [Central denial-log matches](../results/processed/deny_log_coverage.csv) · [Topology notes](../README.md)

### Team reflection

The most useful result was a failed isolation test. Our client could still ping the admin host, even with the default-deny rule in place. Tracing the packet path explained why. The two hosts shared a bridge, so the firewall never saw the request. We would now draw the path for each access rule before choosing where to enforce it.

We also learned to ask which device answered a connection attempt. The client’s SSH timeout matched a firewall log entry. When we tried an unauthorized key from the admin host, the SSH server itself rejected it. Comparing those logs let us explain two failures that would have looked identical in a simple pass/fail table.

### Next experiments

[Team presentation, slide 8](../slides/final-presentation.pdf)

| Design constraint | Next experiment |
|---|---|
| Same-zone peers share a bridge. | Add host-level filtering and repeat the same three peer probes. |
| One machine and one measured session per mode. | Repeat paired runs in alternating order, then repeat on separate machines. |
| Both modes use TLS and SSH keys. Routing and filtering change together. | Add a routed baseline with filtering disabled to isolate the cost of the firewall. |

## References

1. S. Rose, O. Borchert, S. Mitchell, and S. Connelly. *Zero Trust Architecture*. NIST Special Publication 800-207, 2020. [NIST publication](https://csrc.nist.gov/pubs/sp/800/207/final)
2. E. Rescorla. *The Transport Layer Security (TLS) Protocol Version 1.3*. RFC 9846, 2026. [RFC Editor](https://www.rfc-editor.org/rfc/rfc9846.html)
3. T. Ylonen and C. Lonvick, ed. *The Secure Shell (SSH) Authentication Protocol*. RFC 4252, section 7, 2006. [RFC Editor](https://www.rfc-editor.org/rfc/rfc4252#section-7)
4. Netfilter Project. *nft(8)*, “Log statement.” [nftables manual](https://netfilter.org/projects/nftables/manpage.html)

## Appendix · Measured figures

**Access by probe.** The individual rows preserve the distinction between a refusal, a timeout, and a successful connection. [Underlying comparisons](../results/processed/access_comparison.csv)

![Observed access outcomes for the same probes in flat and segmented mode](../results/processed/access_comparison.png)

**Authorized client performance.** The center lines show medians, boxes span the interquartile range, and whiskers extend to p5 and p95. The two figures use different units. [Underlying statistics](../results/processed/perf_stats.csv)

![HTTPS request timing distributions in milliseconds](../results/processed/perf_https_total_ms.png)

![TCP throughput distributions in megabits per second](../results/processed/perf_throughput_mbps.png)

## Use of generative AI

The team used Claude (Anthropic) to explain networking concepts, organize the final report, set up Git, troubleshoot the lab on different operating systems, and draft speaking scripts for the final presentation. We also used Codex (OpenAI) to help write the reflection and this disclosure, edit the report and slides, and organize and check the submission. The team reviewed all AI-assisted material and can explain everything in this submission.
