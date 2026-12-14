# Technical demonstration

Build the images and generate credentials before the session. Start on a local Linux Docker host with `make down && make seg-up`. Define a command for this particular Compose project.

```bash
lab() { docker compose -p cpts455 -f compose/common.yml -f compose/segmented.yml "$@"; }
```

1. Show the route with `lab exec -T client ip route` and the loaded policy with `lab exec -T fw nft -s list table inet lab`. Identify the user bridge and the two hosts that can communicate on it without forwarding.
2. Run `make capture-flows`. Open its `flows.csv` and the corresponding `central.log`. Match the denied client-to-SSH tuple with a `ZT-DENY` line. Compare the user and server captures around that timestamp. Show successful HTTPS with CA validation and the separate admin SSH session.
3. Run `make test-access MODE=segmented`. Use the per-probe output and CSV to distinguish an accepted connection, a host refusal and a timeout. Inspect the D03 and D09 isolation objectives regardless of the command's exit status.
4. Run `make test-fail`. Inspect the invalid-key rejection, the two unique outage markers, and the last HTTPS probe after the rule is restored. Keep this evidence before teardown.
5. Run `make down && make flat-up`, followed by `make test-access MODE=flat`. Compare the same source, destination and port across both run directories. Use the same verified HTTPS client and SSH credentials. Finish with `make down`.
6. Show the paired performance run IDs, counts, median and p95 for RTT, connection setup, HTTPS and throughput. Collect these beforehand on an idle host using the README. Show missing samples or failed runs alongside the successful measurements.

The [25-second recorded backup](demo.webm) shows the actual client route, verified HTTPS response, admin SSH login, client-to-SSH timeout, matching central log record and same-zone ping. The recording preserves the order and timing of the terminal output. The run index and paired performance table support the longer live demonstration.
