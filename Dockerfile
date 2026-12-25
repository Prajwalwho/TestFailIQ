# Multi-stage Dockerfile for all-in-one deployment (Render, Koyeb, Fly, etc.)

# Stage 1: Build the React Frontend
FROM node:20-alpine AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
ARG VITE_API_BASE=/api
ENV VITE_API_BASE=$VITE_API_BASE
RUN npm run build

# Stage 2: Python backend that also serves the built frontend
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=7860

WORKDIR /app

COPY backend/requirements.txt ./
RUN pip install -r requirements.txt

COPY backend/ ./

# Download the embedding model at build time so cold starts need no download
RUN python -c "import sys; sys.path.insert(0, '.'); from ingestion.embedder import get_model; get_model()"

# Built frontend, served by FastAPI from ./static
COPY --from=frontend-builder /app/frontend/dist ./static

EXPOSE 7860
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-7860}"]