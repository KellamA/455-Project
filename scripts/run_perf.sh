#!/usr/bin/env bash
# Run the performance measurements against the running lab.
# Usage: scripts/run_perf.sh flat|segmented [--runs 30] [--warmup 3] ...
# See scripts/run_perf.py --help for every option.
set -euo pipefail
cd "$(dirname "$0")/.."
exec "${PYTHON:-python3}" scripts/run_perf.py "$@"
