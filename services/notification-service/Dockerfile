# =============================================================================
# MediConnect Notification Service - Production Dockerfile
# Multi-stage base inheritance, minimal attack-surface, non-root execution (Port 8005)
# =============================================================================

FROM mediconnect-base:latest

WORKDIR /app

COPY app/ /app/app/

USER appuser

ENV PATH=/home/appuser/.local/bin:$PATH \
    PYTHONPATH=/app \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=8005 \
    SERVICE_PORT=8005 \
    SERVICE_HOST=0.0.0.0

EXPOSE 8005

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request, sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8005/health', timeout=3).getcode() == 200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8005", "--workers", "2", "--proxy-headers", "--forwarded-allow-ips", "*"]
