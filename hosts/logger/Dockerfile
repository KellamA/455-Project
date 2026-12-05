FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends rsyslog iproute2 && rm -rf /var/lib/apt/lists/*
COPY rsyslog.conf /etc/rsyslog.conf
CMD ["rsyslogd", "-n", "-iNONE"]
