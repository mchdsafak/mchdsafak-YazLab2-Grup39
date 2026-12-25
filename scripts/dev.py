"""Windows kısayolları: SUMO penceresiyle deneme yapmak ve veriyi temizlemek için.

Kısayolsuz kullanım: docker compose up -d --build

Proje klasöründe:
  .\\baslat                          servisler + bu bilgisayarda simülasyon
  .\\baslat main_surge --gui         başka senaryo, SUMO penceresiyle
  .\\baslat --control fixed          sabit planla
  .\\baslat --sim-yok                simülasyon olmadan
  .\\durdur                          her şeyi durdurur, veriler kalır
  .\\sifirla                         geliştirme verisini siler, deney koşuları kalır
  .\\sifirla --hepsi                 ClickHouse'daki deney koşularını da siler

Günlük ve geliştirme koşularının sonuçları output/dev/ içindedir.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "simulation"))
from generate_routes import load_yaml, route_path  # noqa: E402

DEV = ROOT / "output" / "dev"
PID_FILE = DEV / "producer.pid"
LOG_FILE = DEV / "producer.log"
EXPERIMENTS = load_yaml("experiments.yaml")
SERVICES = ["spark", "decision-service", "grafana"]  # Kafka, ClickHouse ve init bağlı gelir


def run(*command, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    if check and result.returncode:
        raise SystemExit(f"Hata: {' '.join(command)}\n{(result.stderr or result.stdout)[-1500:]}")
    return result


# --- Docker servisleri ---

def check_docker() -> None:
    if run("docker", "info", check=False).returncode:
        raise SystemExit("Docker çalışmıyor. Docker Desktop'ı açıp tekrar deneyin.")


def compose(*arguments) -> None:
    if subprocess.run(["docker", "compose", *arguments], cwd=ROOT).returncode:
        raise SystemExit("Docker Compose komutu başarısız.")


def wait_healthy(container: str, seconds: int = 240) -> None:
    print(f"{container} bekleniyor...", flush=True)
    deadline = time.monotonic() + seconds
    while run("docker", "inspect", "-f", "{{.State.Health.Status}}", container,
              check=False).stdout.strip() != "healthy":
        if time.monotonic() > deadline:
            raise SystemExit(f"{container} hazır olmadı. Günlük: docker logs {container}")
        time.sleep(2)


def clickhouse(query: str) -> str:
    config = json.loads(run("docker", "compose", "config", "--format", "json").stdout)
    env = config["services"]["clickhouse"]["environment"]
    request = urllib.request.Request(
        "http://localhost:8123/?" + urllib.parse.urlencode({"database": env["CLICKHOUSE_DB"]}),
        data=query.encode("utf-8"),
        headers={"X-ClickHouse-User": env["CLICKHOUSE_USER"],
                 "X-ClickHouse-Key": env["CLICKHOUSE_PASSWORD"]})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.read().decode("utf-8").strip()
    except urllib.error.HTTPError as error:
        raise SystemExit(f"ClickHouse hatası: {error.read().decode('utf-8', 'replace')[:500]}")


# --- Bu bilgisayarda çalışan simülasyon ---

def simulation_pid() -> int | None:
    """Kayıtlı sürecin numarası; numara başka bir programa geçmişse None."""
    if not PID_FILE.exists():
        return None
    pid = int(PID_FILE.read_text())
    command = run("powershell", "-NoProfile", "-Command",
                  f"(Get-CimInstance Win32_Process -Filter 'ProcessId={pid}').CommandLine",
                  check=False).stdout
    return pid if "producer.py" in command else None


def start_simulation(*arguments) -> None:
    DEV.mkdir(parents=True, exist_ok=True)
    environment = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1",
                   # Deneme koşuları deney sonuçlarına ve karşılaştırmaya karışmasın
                   "RESULTS_DIR": "output/dev/results"}
    with LOG_FILE.open("w", encoding="utf-8") as output:
        process = subprocess.Popen(
            [sys.executable, str(ROOT / "simulation" / "producer.py"), *map(str, arguments)],
            cwd=ROOT, env=environment, stdin=subprocess.DEVNULL, stdout=output,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
    PID_FILE.write_text(str(process.pid))
    time.sleep(3)
    if process.poll() is not None:
        raise SystemExit(f"Simülasyon başlayamadı:\n{LOG_FILE.read_text(encoding='utf-8')[-2000:]}")


def stop_simulation() -> None:
    pid = simulation_pid()
    if pid:
        run("taskkill", "/PID", str(pid), "/T", "/F", check=False)  # /T: SUMO da kapansın
        print("Simülasyon durduruldu.")
    PID_FILE.unlink(missing_ok=True)


# --- Komutlar ---

def baslat(args) -> None:
    if args.seed in EXPERIMENTS["seeds"]:
        raise SystemExit(f"Seed {args.seed} deney koşularına ait, veriler karışır. "
                         f"{EXPERIMENTS['seeds']} dışında bir seed verin.")
    check_docker()
    if not args.sim_yok and simulation_pid():
        raise SystemExit("Simülasyon zaten çalışıyor. Önce: .\\durdur")
    compose("up", "-d", "--build", *SERVICES)
    wait_healthy("traffic-spark")

    print("\nHazır. Grafana: http://localhost:3000")
    if not args.sim_yok:
        if not route_path(args.senaryo, args.seed).exists():
            run(sys.executable, "simulation/generate_routes.py",
                "--scenario", args.senaryo, "--seed", str(args.seed))
        options = ["--scenario", args.senaryo, "--control", args.control, "--seed", args.seed]
        options += ["--duration", args.duration] if args.duration is not None else []
        options += ["--speed", args.speed] if args.speed is not None else []
        options += ["--gui"] if args.gui else []
        start_simulation(*options)
        print(f"Simülasyon: {args.senaryo}_{args.control}_{args.seed}")
        print("Canlı izle: Get-Content output\\dev\\producer.log -Wait -Encoding UTF8")
    print("Durdur:     .\\durdur")


def durdur(args) -> None:
    check_docker()
    stop_simulation()
    compose("stop")
    print("Her şey durduruldu, veriler duruyor.")


def sifirla(args) -> None:
    if args.hepsi:
        print("Deney koşularının ClickHouse satırları da silinecek; geri alınamaz.")
        if input("Devam için 'evet' yazın: ").strip().lower() != "evet":
            raise SystemExit("Vazgeçildi, hiçbir şey silinmedi.")
    check_docker()
    stop_simulation()
    # Kafka verisi ve Spark checkpoint'i container içindedir, onlarla birlikte silinir
    compose("rm", "--stop", "--force", "simulation", "decision-service", "spark", "init", "kafka")
    compose("up", "-d", "--build", "clickhouse", "init")
    if run("docker", "wait", "traffic-init").stdout.strip() != "0":
        raise SystemExit("Kurulum başarısız. Günlük: docker logs traffic-init")

    kept = ", ".join("'{}_{}_{}'".format(*r) for r in product(
        EXPERIMENTS["scenarios"], EXPERIMENTS["controls"], EXPERIMENTS["seeds"]))
    for table in ("traffic_metrics", "signal_decisions"):
        clickhouse(f"TRUNCATE TABLE {table}" if args.hepsi else
                   f"DELETE FROM {table} WHERE run_id NOT IN ({kept})")
        print(f"{table}: kalan satır {clickhouse(f'SELECT count() FROM {table}')}")
    if args.hepsi:
        clickhouse("TRUNCATE TABLE stream_progress")
    if DEV.exists():
        shutil.rmtree(DEV)
    print("Sıfırlandı. Yeniden başlat: .\\baslat")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    start = commands.add_parser("baslat")
    start.add_argument("senaryo", nargs="?", default="normal",
                       choices=list(load_yaml("scenarios.yaml")["scenarios"]))
    start.add_argument("--control", default="adaptive", choices=["fixed", "adaptive"])
    start.add_argument("--seed", type=int, default=1)
    start.add_argument("--duration", type=int, help="simülasyon saniyesi")
    start.add_argument("--speed", type=float, help="hız çarpanı")
    start.add_argument("--gui", action="store_true", help="SUMO penceresini aç")
    start.add_argument("--sim-yok", action="store_true", help="simülasyonu başlatma")
    start.set_defaults(run=baslat)
    commands.add_parser("durdur").set_defaults(run=durdur)
    reset = commands.add_parser("sifirla")
    reset.add_argument("--hepsi", action="store_true", help="deney koşularını da sil")
    reset.set_defaults(run=sifirla)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
