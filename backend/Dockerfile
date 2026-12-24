FROM python:3.14.3-slim

WORKDIR /app

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini .
COPY app ./app
COPY training/finetuning/visualization/registry.json ./training/finetuning/visualization/registry.json
COPY training/finetuning/visualization/output_schema.json ./training/finetuning/visualization/output_schema.json

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-keep-alive", "5", "--timeout-graceful-shutdown", "5"]
