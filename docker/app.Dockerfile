# SUMO simülasyonu, karar servisi ve ilk kurulum aynı imajı kullanır
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONIOENCODING=utf-8
# SUMO'nun Linux'ta kullandığı sistem kütüphaneleri
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgl1 libx11-6 libxext6 libxrender1 libatomic1 libexpat1 \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY config config
COPY control control
COPY scripts scripts
COPY simulation simulation
COPY spark/clickhouse spark/clickhouse
