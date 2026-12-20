"""Senaryodaki araç akışlarından SUMO rota dosyası üretir.

Araçlar Poisson sürecine göre, yani rastgele aralıklarla gelir. Aynı seed her
zaman aynı dosyayı verir; sabit ve adaptif kontrol aynı trafikle denenir.

Örnek: python simulation/generate_routes.py --scenario normal --seed 42
"""
import argparse
import os
import random
import re
import subprocess
import tempfile
from pathlib import Path
from xml.sax.saxutils import quoteattr

import sumolib
import yaml

ROOT = Path(__file__).resolve().parent.parent


def load_yaml(name: str) -> dict:
    return yaml.safe_load((ROOT / "config" / name).read_text(encoding="utf-8"))


def route_path(scenario: str, seed: int) -> Path:
    return ROOT / "simulation" / "routes" / f"{scenario}_seed{seed}.rou.xml"


def scenario_flows(scenarios: dict, name: str) -> list[dict]:
    """Senaryonun akışları; base verilmişse önce o senaryonun akışları eklenir."""
    scenario = scenarios[name]
    base = scenario_flows(scenarios, scenario["base"]) if "base" in scenario else []
    return base + scenario["flows"]


def create_trips(flows: list[dict], edges: dict, duration: int, seed: int) -> list[tuple]:
    """(kalkış zamanı, başlangıç, varış) listesi üretir, zamana göre sıralar."""
    rng = random.Random(seed)
    trips = []
    for flow in flows:
        rate = flow["per_hour"] / 3600  # saniyedeki ortalama araç sayısı
        # begin/end verilmişse akış yalnızca o zaman aralığında vardır
        begin, end = flow.get("begin", 0), min(flow.get("end", duration), duration)
        time = begin + rng.expovariate(rate)
        while time < end:
            trips.append((time, edges[flow["from"]], edges[flow["to"]]))
            time += rng.expovariate(rate)
    return sorted(trips)


def write_routes(trips: list[tuple], net: str, target: Path) -> None:
    """duarouter ile her yolculuğa en kısa rotayı bulup dosyaya yazar."""
    lines = ["<routes>"]
    for index, (time, start, end) in enumerate(trips):
        lines.append(
            f'  <trip id="car{index}" depart="{time:.2f}" departLane="best" '
            f'departSpeed="max" from={quoteattr(start)} to={quoteattr(end)}/>'
        )
    lines.append("</routes>")

    with tempfile.TemporaryDirectory() as tmp:
        trip_file = Path(tmp) / "trips.xml"
        trip_file.write_text("\n".join(lines), encoding="utf-8")
        subprocess.run(
            [
                sumolib.checkBinary("duarouter"),
                "--net-file", net,
                "--route-files", str(trip_file),
                "--output-file", target.relative_to(ROOT).as_posix(),
                "--alternatives-output", os.devnull,
                "--write-license", "false",
                "--no-step-log", "true",
            ],
            check=True, cwd=ROOT,
        )

    # Başlıktaki tarih ve klasör yollarını sil: aynı seed birebir aynı dosyayı versin
    text = target.read_text(encoding="utf-8")
    text = re.sub(r"<!--.*?-->\s*", "", text, flags=re.DOTALL)
    target.write_text(text, encoding="utf-8", newline="\n")


def main() -> None:
    settings = load_yaml("settings.yaml")["simulation"]
    config = load_yaml("scenarios.yaml")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", default="normal", choices=config["scenarios"])
    parser.add_argument("--seed", type=int, default=settings["seed"])
    args = parser.parse_args()

    flows = scenario_flows(config["scenarios"], args.scenario)
    trips = create_trips(flows, config["edges"], settings["duration"], args.seed)
    target = route_path(args.scenario, args.seed)
    write_routes(trips, load_yaml("network.yaml")["files"]["net"], target)
    print(f"{target.name}: {len(trips)} araç")


if __name__ == "__main__":
    main()
