FROM node:20-alpine AS frontend-builder

WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim AS backend

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY twiggy/ ./twiggy/
COPY scripts/ ./scripts/
COPY evaluations/ ./evaluations/
COPY data/twiggy_genie_v1/ ./data/twiggy_genie_v1/
COPY --from=frontend-builder /frontend/dist ./frontend/dist

RUN python scripts/import_dataset.py

EXPOSE 8000
CMD ["sh", "-c", "uvicorn twiggy.server:app --host 0.0.0.0 --port ${PORT:-8000}"]
