FROM python:3.11-slim
WORKDIR /app
COPY ingestion/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY common /app/common
COPY ingestion /app
CMD ["python", "worker.py"]
