"""Kurulum testi: SUMO ve TraCI bu bilgisayarda çalışıyor mu?

Geçici klasörde 3 ışıklı kavşaklı yapay bir ağ üretir, config/settings.yaml
içindeki seed ve adım süresiyle kısa bir simülasyon çalıştırır ve TraCI ile
kavşaklardan veri okur. Projenin gerçek ağıyla ilgisi yoktur.
"""
import subprocess
import tempfile
from pathlib import Path

import sumolib
import traci
import yaml

ROOT = Path(__file__).resolve().parent.parent
TEST_STEPS = 60


def create_test_files(folder: Path) -> tuple[Path, Path]:
    """Yan yana 3 ışıklı kavşak ve batıdan doğuya bir araç akışı üretir."""
    net = folder / "test.net.xml"
    subprocess.run(
        [
            sumolib.checkBinary("netgenerate"),
            "--grid", "--grid.x-number", "3", "--grid.y-number", "1",
            "--grid.length", "200", "--grid.attach-length", "200",
            "--tls.set", "A0,B0,C0",
            "-o", str(net),
        ],
        check=True, capture_output=True, text=True,
    )
    routes = folder / "test.rou.xml"
    routes.write_text(
        '<routes><flow id="f" begin="0" end="60" period="3" '
        'from="left0A0" to="C0right0"/></routes>',
        encoding="utf-8",
    )
    return net, routes


def main() -> None:
    settings = yaml.safe_load(
        (ROOT / "config" / "settings.yaml").read_text(encoding="utf-8")
    )["simulation"]

    with tempfile.TemporaryDirectory() as tmp:
        net, routes = create_test_files(Path(tmp))
        traci.start([
            sumolib.checkBinary("sumo"),
            "-n", str(net), "-r", str(routes),
            "--seed", str(settings["seed"]),
            "--step-length", str(settings["step_length"]),
            "--no-step-log", "true",
        ])
        try:
            for _ in range(TEST_STEPS):
                traci.simulationStep()

            print("SUMO sürümü:", traci.getVersion()[1])
            print("Ağdaki araç sayısı:", traci.vehicle.getIDCount())
            junctions = traci.trafficlight.getIDList()
            for junction in junctions:
                lanes = set(traci.trafficlight.getControlledLanes(junction))
                queue = sum(traci.lane.getLastStepHaltingNumber(l) for l in lanes)
                print(f"Kavşak {junction}: bekleyen araç = {queue}")
            if len(junctions) != 3 or traci.vehicle.getIDCount() == 0:
                raise SystemExit("HATA: 3 kavşak ve araç bekleniyordu.")
        finally:
            traci.close()
    print("Kurulum tamam.")


if __name__ == "__main__":
    main()
