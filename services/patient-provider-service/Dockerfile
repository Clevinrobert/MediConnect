# =============================================================================
# MediConnect Patient & Provider Service - Production Dockerfile
# Multi-stage base inheritance, minimal attack-surface, non-root execution
# =============================================================================

FROM mediconnect-base:latest

WORKDIR /app

COPY src/ /app/src/

USER appuser

ENV PATH=/home/appuser/.local/bin:$PATH \
    PYTHONPATH=/app \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    SERVICE_PORT=8002 \
    SERVICE_HOST=0.0.0.0

EXPOSE 8002

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request, sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8002/health', timeout=3).getcode() == 200 else 1)"

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8002", "--workers", "2", "--proxy-headers", "--forwarded-allow-ips", "*"]
