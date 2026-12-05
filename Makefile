MODE ?= segmented
compose = docker compose -p cpts455 -f compose/common.yml -f compose/$(1).yml

.PHONY: keys build flat-up seg-up down test-access
keys:
	./scripts/gen_keys.sh

build:
	$(call compose,segmented) build

flat-up: keys
	$(call compose,flat) up --wait

seg-up: keys
	$(call compose,segmented) up --wait
	./compose/routes.sh

down:
	$(call compose,segmented) down --volumes --remove-orphans
	$(call compose,flat) down --volumes --remove-orphans

test-access:
	./scripts/run_access_tests.sh $(MODE)

IFACE ?= fw-user
DURATION ?= 30

.PHONY: test-fail capture capture-flows
test-fail:
	./scripts/run_failures.sh

capture:
	./scripts/capture.sh $(IFACE) $(DURATION)

capture-flows:
	./scripts/capture_flows.sh

include mk/perf.mk
