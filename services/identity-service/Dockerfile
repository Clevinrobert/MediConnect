# =============================================================================
# MediConnect Identity Service - Production Dockerfile
# Multi-stage, minimal attack-surface, non-root execution
# =============================================================================

# Stage 1: Build stage for dependency resolution
FROM python:3.11-slim AS builder

WORKDIR /build

# Install build dependencies required for compiling C-extensions if needed
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    default-libmysqlclient-dev \
    pkg-config \
    && rm -rf /var/lib/apt/lists/*

# Install python dependencies to local wheels
COPY requirements.txt .
RUN pip install --no-cache-dir --default-timeout=120 --user -r requirements.txt


# Stage 2: Minimal runtime image
FROM python:3.11-slim AS runner

# Security: Non-root user & group creation (UID/GID 10001)
RUN groupadd -g 10001 appgroup && \
    useradd -u 10001 -g appgroup -s /bin/bash -m appuser

WORKDIR /app

# Install runtime library dependencies only
RUN apt-get update && apt-get install -y --no-install-recommends \
    libmariadb3 \
    && rm -rf /var/lib/apt/lists/*

# Copy installed Python packages from builder stage
COPY --from=builder /root/.local /home/appuser/.local

# Copy application source code
COPY src/ /app/src/

# Set ownership to non-root user
RUN chown -R appuser:appgroup /app /home/appuser

# Switch to non-root user
USER appuser

# Environment variables
ENV PATH=/home/appuser/.local/bin:$PATH \
    PYTHONPATH=/app \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    SERVICE_PORT=8001 \
    SERVICE_HOST=0.0.0.0

EXPOSE 8001

# Container healthcheck via native python standard library
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request, sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8001/health', timeout=3).getcode() == 200 else 1)"

# Start Uvicorn production server
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8001", "--workers", "2", "--proxy-headers", "--forwarded-allow-ips", "*"]

