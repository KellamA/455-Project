#!/bin/bash
set -eu
rsyslogd -n -iNONE -f /etc/lab-forward.conf &
"$@" &
# Fail visibly if either the service or its log forwarder stops.
wait -n
exit 1
