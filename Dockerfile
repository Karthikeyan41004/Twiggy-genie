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

RUN python scripts/import_dataset.py

EXPOSE 8000
CMD ["uvicorn", "twiggy.server:app", "--host", "0.0.0.0", "--port", "8000"]
