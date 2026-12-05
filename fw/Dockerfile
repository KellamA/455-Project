FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends nftables ulogd2 rsyslog iproute2 tcpdump \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s /usr/lib/*/ulogd /usr/local/lib/ulogd
COPY fw/nftables.conf /etc/nftables.conf
COPY fw/ulogd.conf /etc/ulogd.conf
COPY hosts/common/forward.conf /etc/lab-forward.conf
COPY fw/start.sh /usr/local/bin/start
ENTRYPOINT ["/usr/local/bin/start"]
