"""Bir koşunun ölçümlerini output/results/<run_id>/ klasörüne kaydeder.

  tripinfo.xml   SUMO'nun araç başına yolculuk çıktısı
  decisions.json uygulanan kararlar ve gecikmeleri
  summary.json   koşunun bütün metrikleri (karşılaştırma bu dosyadan yapılır)
"""
import json
import xml.etree.ElementTree as ElementTree
from datetime import datetime
from pathlib import Path


def seconds_between(start: str, end: str) -> float:
    return (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()


def mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def trip_metrics(tripinfo: Path, sim_seconds: float) -> dict:
    """Araç başına ortalamalar. Koşu bittiğinde yolda veya girişte bekleyen araçlar
    da sayılır; yoksa tıkanan yöntem, yalnızca bitirenlere bakılınca iyi görünürdü.
    """
    trips = [{k: float(t.get(k)) for k in ("depart", "arrival", "duration", "routeLength",
                                         "waitingTime", "waitingCount", "departDelay")}
             for t in ElementTree.parse(tripinfo).getroot().iter("tripinfo")]
    departed = [t for t in trips if t["depart"] >= 0]
    finished = [t for t in departed if t["arrival"] >= 0]
    driving = sum(t["duration"] for t in departed)
    return {
        "vehicles": len(trips),
        "finished": len(finished),
        "unfinished": len(departed) - len(finished),
        "not_departed": len(trips) - len(departed),
        "throughput_per_hour": len(finished) * 3600 / sim_seconds,
        # Ağa giremeyen aracın girişteki beklemesi de sürücünün kaybıdır
        "mean_waiting_time": mean([t["waitingTime"] + t["departDelay"] for t in trips]),
        "mean_travel_time": mean([t["duration"] + t["departDelay"] for t in trips]),
        "mean_stops": mean([t["waitingCount"] for t in departed]),
        "mean_speed": sum(t["routeLength"] for t in departed) / driving if driving else None,
    }


class RunRecorder:
    def __init__(self, folder: Path, info: dict):
        self.folder = folder
        self.info = info
        self.queues = {}     # (kavşak, kol) -> her saniyenin kuyruğu
        self.decisions = []
        folder.mkdir(parents=True, exist_ok=True)
        # Yarıda kesilen koşu, önceki koşunun sonucuyla karışmasın
        for name in ("summary.json", "decisions.json", "tripinfo.xml"):
            (folder / name).unlink(missing_ok=True)
        self.tripinfo = folder / "tripinfo.xml"

    def sumo_options(self) -> list[str]:
        return ["--tripinfo-output", str(self.tripinfo),
                "--tripinfo-output.write-unfinished", "true",
                "--tripinfo-output.write-undeparted", "true"]

    def add_records(self, records: list[dict]) -> None:
        for r in records:
            key = (r["junction_id"], r["approach"])
            self.queues.setdefault(key, []).append(r["queue_length"])

    def add_applied(self, decision: dict, sim_time: float, applied_at: str) -> dict:
        """Gecikme iki parçadır: verinin karara dönüşüp simülasyona ulaşması
        (delivery) ve ışığın güvenle değişebileceği anın beklenmesi (toplam end_to_end).
        Kaydedilen kararı döndürür.
        """
        produced = decision["last_produced_at"]
        self.decisions.append({
            **decision, "applied_sim_time": sim_time, "applied_at": applied_at,
            "delivery_latency": seconds_between(produced, decision["received_at"]),
            "end_to_end_latency": seconds_between(produced, applied_at),
        })
        return self.decisions[-1]

    def save(self, sim_seconds: float, system: dict) -> dict:
        """SUMO kapandıktan sonra çağrılır (tripinfo o zaman tamamlanır)."""
        by_junction = {f"{j}/{a}": mean(q) for (j, a), q in self.queues.items()}
        summary = {
            **self.info,
            "sim_seconds": sim_seconds,
            "traffic": {
                **trip_metrics(self.tripinfo, sim_seconds),
                "mean_queue": mean(list(by_junction.values())),
                "mean_queue_by_approach": by_junction,
            },
            "system": {
                **system,
                "applied_decisions": len(self.decisions),
                "mean_delivery_latency": mean([d["delivery_latency"] for d in self.decisions]),
                "mean_end_to_end_latency": mean([d["end_to_end_latency"]
                                                 for d in self.decisions]),
            },
        }
        for name, content in (("decisions.json", self.decisions), ("summary.json", summary)):
            (self.folder / name).write_text(
                json.dumps(content, ensure_ascii=False, indent=2), encoding="utf-8")
        return summary
