#!/bin/sh
set -eu
install -m 644 /run/keys/admin.pub /etc/ssh/lab_authorized_keys
exec /usr/local/bin/start /usr/sbin/sshd -D
