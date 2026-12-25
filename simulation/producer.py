"""SUMO'yu çalıştırır ve her simülasyon saniyesinde kavşak verisini Kafka'ya gönderir.

Simülasyon gerçek zaman hızında ilerler (settings.yaml: real_time_factor).
Böylece Spark'taki zaman pencereleri ve gecikme ölçümü anlamlı olur.

Örnekler:
  python simulation/producer.py --scenario normal --seed 42
  python simulation/producer.py --scenario main_surge --control adaptive
  python simulation/producer.py --dry-run --duration 10     (Kafka'sız deneme)

Adaptif koşuda control/decision_service.py de çalışıyor olmalı.
"""
import argparse
import json
import os
import time
import uuid
from datetime import datetime, timezone

import traci
from confluent_kafka import Consumer, KafkaException, Producer

from generate_routes import ROOT, load_yaml
from run_recorder import RunRecorder
from signal_controller import SignalController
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


class DecisionReceiver:
    """Karar servisinin bu koşu için gönderdiği kararları okur."""

    def __init__(self, bootstrap_servers: str, topic: str, run_id: str):
        self.run_id = run_id
        self.consumer = Consumer({
            "bootstrap.servers": bootstrap_servers,
            "group.id": f"simulation-{uuid.uuid4()}",  # eski koşuların konumundan devam etmesin
            "auto.offset.reset": "latest",
            "enable.auto.commit": False,
            "allow.auto.create.topics": True,
        })
        self.consumer.subscribe([topic])
        deadline = time.monotonic() + 30
        while not self.consumer.assignment():  # bağlanmadan başlarsa ilk kararlar kaçar
            self.consumer.poll(0.5)
            if time.monotonic() > deadline:
                raise SystemExit(f"{topic} topic'ine bağlanılamadı")

    def receive(self) -> list[dict]:
        """Bekleyen kararları simülasyonu durdurmadan alır."""
        messages = [m for m in self.consumer.consume(50, timeout=0) if not m.error()]
        decisions = [json.loads(m.value()) for m in messages]
        return [d for d in decisions if d["run_id"] == self.run_id]

    def close(self) -> None:
        self.consumer.close()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def main() -> None:
    settings = load_yaml("settings.yaml")
    simulation = settings["simulation"]
    kafka = settings["kafka"]

    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scenario", default="normal",
                        choices=load_yaml("scenarios.yaml")["scenarios"])
    parser.add_argument("--seed", type=int, default=simulation["seed"])
    parser.add_argument("--control", default="fixed", choices=["fixed", "adaptive"],
                        help="adaptive: karar servisinin planları uygulanır")
    parser.add_argument("--duration", type=int, default=simulation["duration"],
                        help="kaç simülasyon saniyesi çalışsın")
    parser.add_argument("--speed", type=float, default=simulation["real_time_factor"],
                        help="hız çarpanı; 0 verilirse beklemeden en hızlı çalışır")
    parser.add_argument("--gui", action="store_true", help="SUMO penceresini aç")
    parser.add_argument("--dry-run", action="store_true",
                        help="Kafka'ya göndermeden mesajları ekrana yaz")
    args = parser.parse_args()

    adaptive = args.control == "adaptive"
    if adaptive and args.dry_run:
        parser.error("--control adaptive için Kafka gerekli, --dry-run ile kullanılamaz")

    run_id = f"{args.scenario}_{args.control}_{args.seed}"
    receiver = applied_sender = None
    if args.dry_run:
        sender = PrintSender()
    else:
        servers = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", kafka["bootstrap_servers"])
        sender = KafkaSender(servers, kafka["topics"]["raw"])
        if adaptive:
            receiver = DecisionReceiver(servers, kafka["topics"]["decisions"], run_id)
            # Ayrı gönderici: ölçüm mesajlarının sayısına karışmasın
            applied_sender = KafkaSender(servers, kafka["topics"]["applied"])

    reader = TrafficReader(load_yaml("network.yaml"),
                           settings["measurement"]["approach_distance"])
    results_dir = os.environ.get("RESULTS_DIR", settings["results_dir"])
    # Kafka'sız deneme, gerçek bir koşunun sonucunun üzerine yazmasın
    recorder = None if args.dry_run else RunRecorder(ROOT / results_dir / run_id, {
        "run_id": run_id, "scenario": args.scenario, "control": args.control,
        "seed": args.seed, "speed": args.speed})
    start_sumo(load_yaml("network.yaml"), simulation, args.scenario, args.seed, args.gui,
               recorder.sumo_options() if recorder else [])
    controller = SignalController(load_yaml("network.yaml"))
    print(f"Koşu başladı: {run_id}")

    started = time.monotonic()
    received = 0
    max_lag = 0.0  # simülasyonun gerçek zamanın en çok ne kadar gerisinde kaldığı
    try:
        while traci.simulation.getTime() < args.duration:
            traci.simulationStep()
            records = reader.read()
            for record in records:
                sender.send({"run_id": run_id, **record})
            if recorder:
                recorder.add_records(records)

            if receiver:
                for decision in receiver.receive():
                    received += 1
                    controller.request({**decision, "received_at": now_iso()})
                for decision in controller.step():
                    applied_sender.send(recorder.add_applied(
                        decision, traci.simulation.getTime(), now_iso()))
                    print(f"{traci.simulation.getTime():.0f}. sn {decision['junction_id']}: "
                          f"{decision['previous_plan']} -> {decision['signal_plan']}", flush=True)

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
        if receiver:
            receiver.close()
            applied_sender.close()

    elapsed = time.monotonic() - started
    print(f"Bitti: {sim_seconds:.0f} simülasyon saniyesi, {elapsed:.1f} gerçek saniye")
    print(f"Gönderilen: {sender.delivered} mesaj ({sender.delivered / elapsed:.1f} mesaj/sn), "
          f"hata: {sender.failed}, en büyük gecikme: {max_lag:.2f} sn")
    if recorder and sim_seconds >= args.duration:  # yarıda kesilen koşu sonuç sayılmaz
        summary = recorder.save(sim_seconds, {
            "sent_messages": sender.delivered, "failed_messages": sender.failed,
            "messages_per_second": sender.delivered / elapsed,
            "max_lag": max_lag, "received_decisions": received})
        system = summary["system"]
        if system["applied_decisions"]:
            print(f"Alınan karar: {received}, uygulanan: {system['applied_decisions']}, "
                  f"uçtan uca gecikme: {system['mean_end_to_end_latency']:.2f} sn "
                  f"(simülasyona ulaşana kadar {system['mean_delivery_latency']:.2f} sn)")
        print(f"Sonuçlar: {recorder.folder.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
