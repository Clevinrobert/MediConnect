# ========================================================
# MediConnect - Unified Container Image
# Multi-purpose Dockerfile for Django Portal & FastAPI REST Services
# ========================================================

FROM python:3.11-slim

# Prevent Python from writing bytecode and enable unbuffered streaming
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app:/app/backend:/app/backend/django_app:/app/backend/fastapi_app

# Set working directory
WORKDIR /app

# Install minimal OS utilities for network diagnostics and health checks
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    netcat-traditional \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies first for Docker layer caching
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r /app/backend/requirements.txt

# Copy complete project source
COPY . /app

# Ensure runtime directories for media, prescriptions, and staticfiles exist
RUN mkdir -p /app/storage/prescriptions /app/protected_documents/prescriptions /app/staticfiles

# Expose Django Web Portal (8080) and FastAPI REST Engine (8000)
EXPOSE 8080 8000

# Default command
CMD ["python", "backend/django_app/manage.py", "runserver", "0.0.0.0:8080"]
