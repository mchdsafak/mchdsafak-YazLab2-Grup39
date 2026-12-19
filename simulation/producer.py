"""SUMO'yu çalıştırır ve her simülasyon saniyesinde kavşak verisini Kafka'ya gönderir.

Simülasyon gerçek zaman hızında ilerler (settings.yaml: real_time_factor).
Böylece Spark'taki zaman pencereleri ve gecikme ölçümü anlamlı olur.

Örnekler:
  python simulation/producer.py --scenario normal --seed 42
  python simulation/producer.py --dry-run --duration 10     (Kafka'sız deneme)
"""
import argparse
import json
import os
import time

import traci
from confluent_kafka import KafkaException, Producer

from generate_routes import load_yaml
from traffic_reader import TrafficReader, start_sumo


class KafkaSender:
    """Kayıtları Kafka'ya gönderir; teslim edilen ve hata veren mesajları sayar."""

    def __init__(self, bootstrap_servers: str, topic: str):
        self.topic = topic
        self.delivered = 0
        self.failed = 0
        self.producer = Producer({
            "bootstrap.servers": bootstrap_servers,
            "linger.ms": 5,  # aynı adımdaki mesajları birlikte gönder
        })
        try:
            # Kafka'ya ulaşılamıyorsa simülasyonu başlatmadan dur
            self.producer.list_topics(timeout=10)
        except KafkaException as error:
            raise SystemExit(f"Kafka'ya bağlanılamadı ({bootstrap_servers}): {error}")

    def _on_delivery(self, error, message) -> None:
        if error:
            self.failed += 1
            print(f"Gönderilemedi: {error}")
        else:
            self.delivered += 1

    def send(self, record: dict) -> None:
        self.producer.produce(
            self.topic,
            key=record["junction_id"],  # aynı kavşağın mesajları sırasını korusun
            value=json.dumps(record, ensure_ascii=False),
            on_delivery=self._on_delivery,
        )
        self.producer.poll(0)  # önceki mesajların teslim bilgisini işle

    def close(self) -> None:
        self.producer.flush(10)


class PrintSender:
    """--dry-run için: kayıtları Kafka yerine ekrana yazar."""

    delivered = failed = 0

    def send(self, record: dict) -> None:
        print(json.dumps(record, ensure_ascii=False))
        self.delivered += 1

    def close(self) -> None:
        pass


def main() -> None:
    settings = load_yaml("settings.yaml")
    simulation = settings["simulation"]
    kafka = settings["kafka"]

    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scenario", default="normal",
                        choices=load_yaml("scenarios.yaml")["scenarios"])
    parser.add_argument("--seed", type=int, default=simulation["seed"])
    parser.add_argument("--duration", type=int, default=simulation["duration"],
                        help="kaç simülasyon saniyesi çalışsın")
    parser.add_argument("--speed", type=float, default=simulation["real_time_factor"],
                        help="hız çarpanı; 0 verilirse beklemeden en hızlı çalışır")
    parser.add_argument("--gui", action="store_true", help="SUMO penceresini aç")
    parser.add_argument("--dry-run", action="store_true",
                        help="Kafka'ya göndermeden mesajları ekrana yaz")
    args = parser.parse_args()

    # Şimdilik yalnızca sabit zamanlı kontrol var; adaptif kontrol karar servisiyle gelecek
    run_id = f"{args.scenario}_fixed_{args.seed}"
    if args.dry_run:
        sender = PrintSender()
    else:
        servers = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", kafka["bootstrap_servers"])
        sender = KafkaSender(servers, kafka["topics"]["raw"])

    reader = TrafficReader(load_yaml("network.yaml"),
                           settings["measurement"]["approach_distance"])
    start_sumo(load_yaml("network.yaml"), simulation, args.scenario, args.seed, args.gui)
    print(f"Koşu başladı: {run_id}")

    started = time.monotonic()
    max_lag = 0.0  # simülasyonun gerçek zamanın en çok ne kadar gerisinde kaldığı
    try:
        while traci.simulation.getTime() < args.duration:
            traci.simulationStep()
            for record in reader.read():
                sender.send({"run_id": run_id, **record})

            if args.speed > 0:
                # Bu adımın bitmesi gereken gerçek zamana kadar bekle
                target = traci.simulation.getTime() / args.speed
                ahead = target - (time.monotonic() - started)
                if ahead > 0:
                    time.sleep(ahead)
                else:
                    max_lag = max(max_lag, -ahead)
    except KeyboardInterrupt:
        print("Durduruldu.")
    finally:
        sim_seconds = traci.simulation.getTime()
        traci.close()
        sender.close()

    elapsed = time.monotonic() - started
    print(f"Bitti: {sim_seconds:.0f} simülasyon saniyesi, {elapsed:.1f} gerçek saniye")
    print(f"Gönderilen: {sender.delivered} mesaj ({sender.delivered / elapsed:.1f} mesaj/sn), "
          f"hata: {sender.failed}, en büyük gecikme: {max_lag:.2f} sn")


if __name__ == "__main__":
    main()
