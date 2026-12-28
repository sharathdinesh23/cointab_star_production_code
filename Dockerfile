FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY . .

RUN mkdir -p /app/output /app/downloads /app/logs

EXPOSE 8501

# Default command runs the backend sync & report job (override in compose/CLI for Streamlit)
CMD ["python", "main.py"]
