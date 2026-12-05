#!/bin/bash
set -eu
nft -c -f /etc/nftables.conf
nft -f /etc/nftables.conf
rsyslogd -n -iNONE -f /etc/lab-forward.conf &
ulogd -c /etc/ulogd.conf &
wait -n
exit 1
