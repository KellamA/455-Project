MODE       ?= segmented
RUNS       ?= 30
WARMUP     ?= 3
IPERF_TIME ?= 5
IPERF_PORT ?= 5201
TOOLS      ?= ping,curl,iperf3
PYTHON     ?= python3

.PHONY: test-perf analyze

test-perf:
	PYTHON=$(PYTHON) ./scripts/run_perf.sh $(MODE) --runs $(RUNS) --warmup $(WARMUP) \
		--iperf-time $(IPERF_TIME) --iperf-port $(IPERF_PORT) --tools $(TOOLS)

analyze:
	$(PYTHON) analysis/analyze.py
