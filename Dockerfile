# ============================================
# Dockerfile for Google Cloud Run (Multi-stage)
# JKS Engine V2.5 - FastAPI + Vite Frontend
# ============================================

# --- Stage 1: Build Frontend (Node.js) ---
FROM node:18-slim AS builder

WORKDIR /app

# Copy package files
COPY package.json package-lock.json ./
RUN npm ci

# Copy frontend source code
COPY vite.config.js ./
COPY *.html ./
COPY *.js ./
COPY *.css ./
COPY js/ ./js/
COPY cypress/ ./cypress/

# Build optimized production assets
# Output will be in /app/dist
RUN npm run build


# --- Stage 2: Runtime (Python) ---
FROM python:3.10-slim

WORKDIR /app

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DEBIAN_FRONTEND=noninteractive \
    PORT=8080

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    g++ \
    && rm -rf /var/lib/apt/lists/*

# Copy python requirements
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy application backend code
COPY app/ ./app/

# Copy built frontend assets from builder stage
COPY --from=builder /app/dist ./dist

# Create logs directory
RUN mkdir -p logs

# Expose port
EXPOSE 8080

# Run with gunicorn
CMD exec gunicorn app.main:app \
    --workers 2 \
    --worker-class uvicorn.workers.UvicornWorker \
    --bind 0.0.0.0:${PORT:-8080} \
    --timeout 300 \
    --keep-alive 5 \
    --max-requests 1000 \
    --log-level info
