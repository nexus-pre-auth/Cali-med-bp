# syntax=docker/dockerfile:1
#
# Autonomous HCAI Compliance Engine.
#
# Two stages so build tooling never reaches the runtime image, and a build
# argument so the image carries only the layers it needs:
#
#   docker build -t hcai:cli  --build-arg LAYERS="requirements.txt" .
#   docker build -t hcai:api  .                                  # core + web
#   docker build -t hcai:full --build-arg LAYERS="requirements-web.txt requirements-ml.txt requirements-rag.txt" .
#
# The RAG layer pulls torch (~1.2 GB). It is excluded by default because the
# service degrades to template generation without it and reports that state on
# /readyz, rather than failing.
#
# No apt-get anywhere. python:slim already ships useradd, libffi.so.8 and the
# CA trust store, and every pinned dependency installs from a wheel — so the
# build needs no Debian mirror and the image carries no compiler. Set
# INSTALL_BUILD_DEPS=1 if a future dependency has no wheel for your platform.

ARG PYTHON_VERSION=3.13

# --------------------------------------------------------------------------
# Stage 1 — build the virtual environment
# --------------------------------------------------------------------------
FROM python:${PYTHON_VERSION}-slim-bookworm AS builder

ARG LAYERS="requirements-web.txt"
ARG INSTALL_BUILD_DEPS=0

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN if [ "$INSTALL_BUILD_DEPS" = "1" ]; then \
        apt-get update && \
        apt-get install -y --no-install-recommends build-essential libffi-dev && \
        rm -rf /var/lib/apt/lists/*; \
    fi

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Dependency manifests are copied before the source, so editing code does not
# invalidate the cached dependency layer.
#
# ca-bundle.cr[t] is an OPTIONAL extra root certificate. The bracket glob makes
# it optional — COPY of a plain missing path fails the build. Hospital IT
# commonly terminates TLS at an inspecting proxy with a private root, and
# without its certificate pip cannot reach an index at all. Drop the PEM in as
# ca-bundle.crt to build behind one; omit it and nothing changes. It is used
# in this stage only and never reaches the runtime image.
COPY requirements*.txt ca-bundle.cr[t] ./
RUN if [ -f ca-bundle.crt ]; then \
        cp ca-bundle.crt /usr/local/share/ca-certificates/extra-root.crt && \
        update-ca-certificates && \
        export PIP_CERT=/etc/ssl/certs/ca-certificates.crt; \
    fi; \
    python -m pip install --upgrade pip setuptools wheel && \
    for layer in ${LAYERS}; do python -m pip install -r "$layer" || exit 1; done && \
    rm -f ca-bundle.crt

# --------------------------------------------------------------------------
# Stage 2 — runtime
# --------------------------------------------------------------------------
FROM python:${PYTHON_VERSION}-slim-bookworm AS runtime

LABEL org.opencontainers.image.title="hcai-compliance-engine" \
      org.opencontainers.image.description="HCAI plan review comment generation for California healthcare construction" \
      org.opencontainers.image.source="https://github.com/nexus-pre-auth/Cali-med-bp"

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=8000 \
    LOG_FORMAT=json

RUN useradd --create-home --uid 10001 hcai

COPY --from=builder /opt/venv /opt/venv

WORKDIR /app
COPY --chown=hcai:hcai . .

# The writable surface, created here rather than at import time: config.py
# deliberately creates nothing on import, so the image also runs with a
# read-only root filesystem (mount a volume or tmpfs over /app/output).
RUN rm -f ca-bundle.crt \
 && mkdir -p /app/output /app/data/feedback /app/data/metrics /app/data/models \
 && chown -R hcai:hcai /app/output /app/data

USER hcai

EXPOSE 8000

# Liveness only — /healthz touches no dependency, so it answers while the
# vector index is still warming. Readiness gating belongs to the orchestrator,
# which should probe /readyz.
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s --retries=3 \
  CMD ["sh", "-c", "python -c \"import os,urllib.request;urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','8000')+'/healthz',timeout=2)\""]

# JSON form, with sh -c so $PORT expands and exec makes uvicorn PID 1 — it
# handles SIGTERM itself, so no init shim is needed for clean shutdown.
CMD ["sh", "-c", "exec uvicorn asgi:app --host 0.0.0.0 --port \"$PORT\" --no-access-log"]
