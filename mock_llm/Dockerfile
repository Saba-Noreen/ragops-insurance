FROM python:3.11-slim
WORKDIR /app
COPY mock_llm/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY common /app/common
COPY mock_llm /app
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
