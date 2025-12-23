# ============================================
# Dockerfile untuk Google Cloud Run
# JKS Engine V2.5 - FastAPI Application
# ============================================

# Use Python 3.10 slim untuk size yang lebih kecil
FROM python:3.10-slim

# Set working directory
WORKDIR /app

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DEBIAN_FRONTEND=noninteractive \
    PORT=8080

# Install system dependencies
# OR-Tools dan beberapa package Python memerlukan build tools
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    g++ \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first untuk optimize layer caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY app/ ./app/

# Copy static files (HTML, JS, CSS)
COPY *.html ./
COPY *.js ./
COPY *.css ./

# Create logs directory (jika diperlukan)
RUN mkdir -p logs

# Expose port (Cloud Run akan override dengan PORT env var)
EXPOSE 8080

# Health check untuk Cloud Run
# Note: Cloud Run memiliki built-in health check, ini optional
# HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
#     CMD python -c "import requests; requests.get('http://localhost:${PORT:-8080}/api/health', timeout=5)" || exit 1

# Run dengan gunicorn untuk production
# Cloud Run akan inject PORT environment variable
CMD exec gunicorn app.main:app \
    --workers 2 \
    --worker-class uvicorn.workers.UvicornWorker \
    --bind 0.0.0.0:${PORT:-8080} \
    --timeout 300 \
    --keep-alive 5 \
    --max-requests 1000 \
    --max-requests-jitter 100 \
    --access-logfile - \
    --error-logfile - \
    --log-level info
