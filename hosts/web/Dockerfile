FROM debian:bookworm-slim
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends nginx rsyslog iproute2 netcat-openbsd iperf3 && rm -rf /var/lib/apt/lists/*
COPY common/forward.conf /etc/lab-forward.conf
COPY common/start.sh /usr/local/bin/start
COPY web/nginx.conf /etc/nginx/nginx.conf
ENTRYPOINT ["/usr/local/bin/start"]
CMD ["nginx", "-g", "daemon off;"]
