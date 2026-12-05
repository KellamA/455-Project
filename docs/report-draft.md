# Evaluating zero-trust network segmentation and least-privilege access controls

Darron Li, Jackson Lusk and Kellam Adams · CptS 455

**Working draft.** The team supplies the architecture figure, experimental findings, interpretation and conclusion before submission.

## Research question

How much unauthorized reachability does segmentation remove, and what does it cost an authorized client in round-trip time, connection setup, HTTPS response time and throughput?

## Experimental design

The flat baseline connects five endpoints to a single bridge. The segmented configuration assigns the same endpoints to user, server and management bridges. A router joins those bridges. Each endpoint uses the same image, service configuration and credentials in both conditions. HTTPS validates the web certificate against the lab CA. Administrative SSH uses a dedicated key. The comparison therefore varies topology and filtering together. It cannot estimate a separate causal effect for enabling TLS or key authentication.

**Team figure.** Insert the team-drawn diagram here. Label the hosts and services, permitted protocols and destinations, enforcement point, capture interfaces and performance endpoints.

## Access and observability

The access suite records a verified HTTPS request, a key-authenticated SSH session and fixed TCP and ICMP probes. The regular client represents the compromised-user starting point. The central logger collects application and firewall records over TCP. Correlate a denial by timestamp, source, destination, protocol and port. Analyze direct communication on each shared bridge separately because those packets can reach peers without traversing the router.

## Performance and recovery methods

The performance runner uses the client and web network namespaces in both modes. It records three warm-ups and at least 30 measured iterations per tool. Report the successful sample count, failure count, median and p95 with units and both run IDs. The HTTPS timings distinguish TCP establishment, TLS handshake and total request duration. iperf3 measures bulk TCP throughput on a dedicated port.

The failure suite tests an unauthorized key, collects application behavior and queued log markers during a logger outage, and temporarily removes the HTTPS allow rule. The recovery measurement spans restoration of the rule through the first subsequent verified HTTPS request.

## Experimental evidence

[Paired access results](../results/processed/access_comparison.csv) · [Access rates](../results/processed/access_rates.csv) · [Central log matches](../results/processed/deny_log_coverage.csv) · [Failure and recovery steps](../results/raw/20261204T203113484005Z_segmented_failures/results.csv)

![Observed access outcomes for the same probes in flat and segmented mode](../results/processed/access_comparison.png)

[Performance table with median, p95 and sample sizes](../results/processed/perf_comparison.md) · [Raw run provenance](deliverables.md)

![HTTPS request timing distributions, in milliseconds](../results/processed/perf_https_total_ms.png)

![TCP throughput distributions, in megabits per second](../results/processed/perf_throughput_mbps.png)

## Team results and interpretation

| Question | Evidence for the team to cite |
|---|---|
| Which intended flows worked, and which unauthorized attempts were blocked? | Paired access CSVs, denominators, mismatch rows and matching log entries |
| Which same-zone paths remained reachable, and at what layer? | Source/destination probes, TCP refusal or success, echo replies and the team diagram |
| What overhead occurred for permitted services? | Comparable performance runs, median and p95 with units, sample counts and failed measurements |
| Which services and records survived each failure? | Failure steps, timestamps, central markers and recovery timing |
| Which conclusions transfer beyond this lab? | Host and kernel metadata, shared-host scheduling, topology, measured sample sizes and simultaneous changes between conditions |

**Team conclusion.** State the answer to the research question, the strongest supporting measurements, where the policy fell short and the limits of the comparison.
