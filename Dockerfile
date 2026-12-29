FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    CLAIMGUARD_HOST=0.0.0.0 \
    PORT=8765 \
    CLAIMGUARD_DEMO_MODE=public \
    CLAIMGUARD_TRUST_PROXY=false \
    CLAIMGUARD_STATE=/app/runtime

WORKDIR /app

# Create non-root runtime user
RUN groupadd -r claimguard && useradd -r -g claimguard -d /app -s /sbin/nologin claimguard

# Install runtime dependencies only (no pytest/dev bloat)
COPY requirements.txt /app/
RUN python -m pip install --no-cache-dir -r requirements.txt --only-binary=:all:

# Copy application source, static assets, and aggregate evidence only
COPY claimguard /app/claimguard
COPY evidence /app/evidence

RUN mkdir -p /app/runtime && chown -R claimguard:claimguard /app

USER claimguard

EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import os, urllib.request; p = os.environ.get('PORT', '8765'); urllib.request.urlopen('http://127.0.0.1:' + p + '/healthz', timeout=4)"

CMD ["python", "-m", "claimguard.platform_app", "--profile", "demo"]
