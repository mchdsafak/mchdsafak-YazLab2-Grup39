"""config/experiments.yaml'daki deneyleri çalıştırır; sonuçlar output/results/ içine yazılır.

Kafka, Spark akışı ve control/decision_service.py önceden çalışıyor olmalıdır.
Tamamlanmış koşular atlanır; yarıda kalırsa aynı komutla devam edilir.

Örnekler:
  python scripts/run_experiments.py
  python scripts/run_experiments.py --scenarios main_surge --seeds 42
  python scripts/run_experiments.py --force     (bitmiş koşuları da yeniden yap)
"""
import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "simulation"))
from generate_routes import load_yaml, route_path  # noqa: E402


def run_script(name: str, *arguments, log: Path | None = None) -> int:
    command = [sys.executable, str(ROOT / "simulation" / name), *map(str, arguments)]
    environment = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
    if log is None:
        return subprocess.run(command, cwd=ROOT, env=environment).returncode
    with log.open("w", encoding="utf-8") as output:
        return subprocess.run(command, cwd=ROOT, env=environment,
                              stdout=output, stderr=subprocess.STDOUT).returncode


def run_one(scenario: str, control: str, seed: int, results: Path) -> str | None:
    """Bir koşuyu çalıştırır; hata varsa açıklamasını döndürür."""
    folder = results / f"{scenario}_{control}_{seed}"
    folder.mkdir(parents=True, exist_ok=True)
    log = folder / "run.log"
    code = run_script("producer.py", "--scenario", scenario, "--control", control,
                      "--seed", seed, log=log)
    if code or not (folder / "summary.json").exists():
        return f"başarısız (kod {code}), ayrıntı: {log.relative_to(ROOT)}"
    return None


def warnings(summary: dict, max_lag: float) -> list[str]:
    system = summary["system"]
    found = []
    if system["failed_messages"]:
        found.append(f"{system['failed_messages']} mesaj Kafka'ya gitmedi")
    if system["max_lag"] > max_lag:
        found.append(f"simülasyon {system['max_lag']:.1f} sn geride kaldı")
    if (summary["control"] == "adaptive" and summary["scenario"] != "normal"
            and not system["received_decisions"]):
        found.append("hiç karar gelmedi; Spark ve karar servisi çalışıyor mu?")
    return found


def main() -> None:
    config = load_yaml("experiments.yaml")
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scenarios", nargs="+", default=config["scenarios"],
                        choices=load_yaml("scenarios.yaml")["scenarios"])
    parser.add_argument("--controls", nargs="+", default=config["controls"],
                        choices=["fixed", "adaptive"])
    parser.add_argument("--seeds", nargs="+", type=int, default=config["seeds"])
    parser.add_argument("--jobs", type=int, default=config["parallel_runs"],
                        help="aynı anda kaç koşu çalışsın")
    parser.add_argument("--force", action="store_true", help="bitmiş koşuları da yeniden yap")
    args = parser.parse_args()

    results = ROOT / load_yaml("settings.yaml")["results_dir"]
    # Rotalar her zaman güncel ayarlardan üretilir; iki kontrol aynı dosyayı kullanır
    if run_script("signal_plans.py"):
        raise SystemExit("Sinyal planları üretilemedi")
    for scenario, seed in product(args.scenarios, args.seeds):
        if run_script("generate_routes.py", "--scenario", scenario, "--seed", seed):
            raise SystemExit(f"Rota üretilemedi: {route_path(scenario, seed).name}")

    runs = [run for run in product(args.scenarios, args.controls, args.seeds)
            if args.force or not (results / "{}_{}_{}".format(*run) / "summary.json").exists()]
    print(f"{len(runs)} koşu yapılacak, aynı anda {args.jobs}", flush=True)

    failed = 0
    with ThreadPoolExecutor(args.jobs) as pool:
        futures = {pool.submit(run_one, *run, results): "{}_{}_{}".format(*run) for run in runs}
        for done, future in enumerate(as_completed(futures), 1):
            run_id = futures[future]
            error = future.result()
            if error:
                failed += 1
                print(f"[{done}/{len(runs)}] {run_id}: {error}", flush=True)
                continue
            summary = json.loads((results / run_id / "summary.json").read_text(encoding="utf-8"))
            traffic, system = summary["traffic"], summary["system"]
            print(f"[{done}/{len(runs)}] {run_id}: bekleme {traffic['mean_waiting_time']:.1f} sn, "
                  f"uygulanan karar {system['applied_decisions']}", flush=True)
            for text in warnings(summary, config["max_lag_warning"]):
                print(f"    UYARI: {text}", flush=True)
    if failed:
        raise SystemExit(f"{failed} koşu başarısız. Aynı komut yalnızca eksikleri yapar.")


if __name__ == "__main__":
    main()
