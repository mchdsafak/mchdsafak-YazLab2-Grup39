"""traffic.metrics'i okur, plan değişikliği kararlarını traffic.decisions'a yazar.

Yalnızca adaptif koşulara (run_id içinde _adaptive_) karar üretir; sabit koşular
karşılaştırma için kendi planında kalır.

Örnek: python control/decision_service.py
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from confluent_kafka import Consumer, Producer

from decision_engine import DecisionEngine

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "simulation"))
from generate_routes import load_yaml  # noqa: E402


def main() -> None:
    kafka = load_yaml("settings.yaml")["kafka"]
    topics = kafka["topics"]
    servers = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", kafka["bootstrap_servers"])

    engine = DecisionEngine(load_yaml("decision.yaml"))
    producer = Producer({"bootstrap.servers": servers, "linger.ms": 5})
    consumer = Consumer({
        "bootstrap.servers": servers,
        "group.id": "decision-service",
        "auto.offset.reset": "latest",
        "allow.auto.create.topics": True,
    })
    consumer.subscribe([topics["metrics"]])
    print(f"Karar servisi dinliyor: {topics['metrics']} ({servers})", flush=True)

    try:
        while True:
            message = consumer.poll(1.0)
            if message is None:
                continue
            if message.error():
                print(f"Kafka hatası: {message.error()}", flush=True)
                continue
            try:
                metric = json.loads(message.value())
                if "_adaptive_" not in metric["run_id"]:
                    continue
                decision = engine.process(metric)
            except (ValueError, KeyError, TypeError) as error:
                # Bozuk bir mesaj servisi durdurmasın
                print(f"Geçersiz mesaj atlandı: {error!r}", flush=True)
                continue
            if decision is None:
                continue

            decision["decided_at"] = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
            producer.produce(topics["decisions"], key=decision["junction_id"],
                             value=json.dumps(decision, ensure_ascii=False))
            producer.poll(0)
            print(f"{decision['junction_id']}: {decision['previous_plan']} -> "
                  f"{decision['signal_plan']} | {decision['reason']}", flush=True)
    except KeyboardInterrupt:
        print("Durduruldu.")
    finally:
        producer.flush(10)
        consumer.close()


if __name__ == "__main__":
    main()
