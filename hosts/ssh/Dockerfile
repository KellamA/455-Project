FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends openssh-server rsyslog iproute2 netcat-openbsd \
    && rm -rf /var/lib/apt/lists/* /etc/ssh/ssh_host_* \
    && useradd --create-home --password '*' lab && mkdir -p /run/sshd
COPY common/forward.conf /etc/lab-forward.conf
COPY common/start.sh /usr/local/bin/start
COPY ssh/sshd_config /etc/ssh/sshd_config
COPY ssh/start.sh /usr/local/bin/start-ssh
ENTRYPOINT ["/usr/local/bin/start-ssh"]
