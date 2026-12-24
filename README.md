# YazLab2 - Grup 39

SUMO, Kafka, Spark Streaming, ClickHouse ve Grafana ile trafik verisi isleme ve sinyal kontrol calismasi.

## Dosyalar
- docker-compose.yml: servisler
- spark/stream_traffic.py: kafka'dan okuyup traffic_db.traffic_metrics_windowed tablosuna yazan akis
- spark/grafana/: dashboard json

## Calistirma
docker compose up -d
spark-submit spark/stream_traffic.py
Grafana'ya girip spark/grafana altindaki json'u ice aktardim.
