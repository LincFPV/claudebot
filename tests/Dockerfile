FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
      python3 python3-venv python3-pil python3-pytest ca-certificates curl gnupg procps rtl-sdr rtl-433 && \
    python3 -m venv --system-site-packages /venv && /venv/bin/pip install --no-cache-dir buildhat==0.9.0 meshtastic==2.7.11 lgpio && \
    install -d /etc/apt/keyrings && \
    curl -fsSL https://downloads.claude.ai/keys/claude-code.asc -o /etc/apt/keyrings/claude-code.asc && \
    gpg --show-keys --with-colons /etc/apt/keyrings/claude-code.asc | grep -q 31DDDE24DDFAB679F42D7BD2BAA929FF1A7ECACE && \
    echo "deb [signed-by=/etc/apt/keyrings/claude-code.asc] https://downloads.claude.ai/claude-code/apt/stable stable main" > /etc/apt/sources.list.d/claude-code.list && \
    apt-get update && apt-get install -y claude-code && claude --version
RUN DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends dump1090-mutability fonts-dejavu-core
WORKDIR /app
