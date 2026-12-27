FROM python:3.12-slim

ENV DEBIAN_FRONTEND=noninteractive \
    DISPLAY=:99 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    chromium \
    xvfb \
    x11vnc \
    novnc \
    websockify \
    fluxbox \
    fonts-liberation \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir playwright

WORKDIR /app
COPY browser_server.py entrypoint.sh /app/
RUN chmod +x /app/entrypoint.sh

EXPOSE 6080 18880
ENTRYPOINT ["/app/entrypoint.sh"]
