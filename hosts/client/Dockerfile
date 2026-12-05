FROM debian:bookworm-slim
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends curl openssh-client iproute2 netcat-openbsd iperf3 iputils-ping libcap2-bin \
    && if getcap /usr/bin/ping | grep -q cap_net_raw; then setcap -r /usr/bin/ping; fi \
    && rm -rf /var/lib/apt/lists/*
CMD ["sleep", "infinity"]
