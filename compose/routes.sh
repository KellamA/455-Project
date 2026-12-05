#!/usr/bin/env bash
# Rootful local Docker Engine only. Enter only the network namespace.
set -euo pipefail
compose=(docker compose -p cpts455 -f compose/common.yml -f compose/segmented.yml)
root=()
(( EUID == 0 )) || root=(sudo)
services=(client admin web ssh logger)
if [[ ${1:-} == logger ]]; then services=(logger); fi
for service in "${services[@]}"; do
    id=$("${compose[@]}" ps -q "$service")
    namespace=$(docker inspect -f '{{.NetworkSettings.SandboxKey}}' "$id")
    address=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$id")
    [[ $namespace == /var/run/docker/netns/* && $address =~ ^10\.10\.(10|20|30)\.[0-9]+$ ]]
    gateway=${address%.*}.1
    # The sandbox handle selects the container network namespace without PID reuse races.
    "${root[@]}" nsenter --net="$namespace" -- ip route replace default via "$gateway"
    "${compose[@]}" exec -T "$service" ip -4 route show default
done
