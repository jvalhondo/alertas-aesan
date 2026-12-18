# Plan B: ejecutar lo mismo en un servidor propio (por ejemplo, con cron cada 30 minutos).
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY alertas_aesan ./alertas_aesan
ENV STATE_PATH=/data/state.json
VOLUME ["/data"]
CMD ["python", "-m", "alertas_aesan"]
