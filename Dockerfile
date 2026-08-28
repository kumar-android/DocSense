# DocSense — Dockerfile
# Python 3.12 slim base

FROM python:3.12-slim

WORKDIR /app

# Install system dependencies (build tools if needed for wheel builds)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Install Python requirements
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY app/ app/
COPY frontend/ frontend/
COPY scripts/ scripts/
COPY evaluation/ evaluation/
COPY .env.example .env

# Create data directories
RUN mkdir -p data/documents data/sample_documents data/chroma

# Expose port
EXPOSE 8000

# Run FastAPI with Uvicorn
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
