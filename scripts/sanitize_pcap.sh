#!/usr/bin/env bash
# Strip payloads from a pcap before it is committed (headers only).
# Usage: scripts/sanitize_pcap.sh IN.pcap OUT.pcap
set -euo pipefail
exec python3 "$(dirname "$0")/sanitize_pcap.py" "$@"
