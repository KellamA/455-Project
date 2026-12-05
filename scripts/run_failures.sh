#!/usr/bin/env bash
# Failure scenarios: bad SSH key, logger down, incorrect firewall rule.
# Segmented mode only. Usage: scripts/run_failures.sh
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 scripts/failure_tests.py
