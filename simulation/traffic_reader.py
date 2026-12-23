"""Kavşaklardan TraCI ile trafik verisi okur.

Her kavşakta iki kol ayrı ölçülür: main (ana yol) ve side (yan yol). Böylece
karar servisi yoğunluğun hangi yönde olduğunu bilebilir.

Örnek: python simulation/traffic_reader.py --gui
"""
import argparse
from datetime import datetime, timezone

import sumolib
import traci

from generate_routes import ROOT, load_yaml, route_path
from signal_plans import PLANS_FILE


def find_approaches(net, signal: str, main_road: str, min_distance: float) -> dict:
    """Kavşağa giren şeritleri kollara ayırır: {"main": [...], "side": [...]}.

    Son yol parçası kısa olabildiği için, aynı cadde boyunca geriye doğru en az
    min_distance metre gidilir. Başka bir ışıklı kavşağa gelince durulur.
    """
    signal_lanes = {
        connection[0] for light in net.getTrafficLights()
        for connection in light.getConnections()
    }
    signal_edges = {lane.getEdge() for lane in signal_lanes}
    incoming = {c[0].getEdge() for c in net.getTLS(signal).getConnections()}

    approaches = {"main": [], "side": []}
    for edge in sorted(incoming, key=lambda e: e.getID()):
        name = edge.getName()
        chain = [edge]
        while sum(e.getLength() for e in chain) < min_distance:
            previous = [
                e for e in chain[-1].getIncoming()
                if name and e.getName() == name
                and e not in signal_edges and e not in chain
            ]
            if not previous:
                break
            chain.append(previous[0])
        group = "main" if name == main_road else "side"
        approaches[group] += [lane.getID() for e in chain for lane in e.getLanes()]
    return approaches


def measure(lanes: list[str]) -> dict:
    """Şeritlerdeki araçlardan o anki göstergeleri hesaplar."""
    vehicles = [v for lane in lanes for v in traci.lane.getLastStepVehicleIDs(lane)]
    speeds = [traci.vehicle.getSpeed(v) for v in vehicles]
    waits = [traci.vehicle.getWaitingTime(v) for v in vehicles]

    used = sum(traci.lane.getLength(lane) * traci.lane.getLastStepOccupancy(lane)
               for lane in lanes)
    total = sum(traci.lane.getLength(lane) for lane in lanes)
    return {
        "vehicle_count": len(vehicles),
        # SUMO'da 0.1 m/s altındaki araç duruyor sayılır
        "queue_length": sum(speed < 0.1 for speed in speeds),
        "mean_speed": round(sum(speeds) / len(speeds), 2) if speeds else None,
        "mean_waiting_time": round(sum(waits) / len(waits), 2) if waits else 0.0,
        "occupancy": round(used / total, 4),
    }


class TrafficReader:
    """Ayarlardaki bütün kavşaklar için kayıt üretir."""

    def __init__(self, network: dict, approach_distance: float):
        net = sumolib.net.readNet(str(ROOT / network["files"]["net"]))
        self.junctions = [
            (j["id"], j["signal"],
             find_approaches(net, j["signal"], network["main_road"], approach_distance))
            for j in network["junctions"]
        ]

    def read(self) -> list[dict]:
        """Şu anki simülasyon adımı için kavşak ve kol başına bir kayıt."""
        sim_time = traci.simulation.getTime()
        produced_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        return [
            {
                "junction_id": junction_id,
                "approach": approach,
                "sim_time": sim_time,
                "produced_at": produced_at,
                "signal_plan": traci.trafficlight.getProgram(signal),
                "signal_phase": traci.trafficlight.getPhase(signal),
                **measure(lanes),
            }
            for junction_id, signal, approaches in self.junctions
            for approach, lanes in approaches.items()
        ]


def start_sumo(network: dict, simulation: dict, scenario: str, seed: int,
               gui: bool = False, options: list[str] = ()) -> None:
    """SUMO'yu senaryonun rota dosyasıyla başlatır ve TraCI ile bağlanır."""
    routes = route_path(scenario, seed)
    if not routes.exists():
        raise SystemExit(
            f"{routes.name} yok. Önce çalıştırın: python simulation/generate_routes.py "
            f"--scenario {scenario} --seed {seed}")
    if not PLANS_FILE.exists():
        raise SystemExit(f"{PLANS_FILE.name} yok. Önce çalıştırın: "
                         f"python simulation/signal_plans.py")
    command = [
        sumolib.checkBinary("sumo-gui" if gui else "sumo"),
        "--net-file", str(ROOT / network["files"]["net"]),
        "--route-files", str(routes),
        "--additional-files", str(PLANS_FILE),
        "--seed", str(seed),
        "--step-length", str(simulation["step_length"]),
        "--no-step-log", "true",
        *options,
    ]
    if gui:
        command += ["--start", "true", "--delay", "100"]
    traci.start(command)

    # Koşu her zaman sabit planla başlar; adaptif kontrolde karar servisi değiştirir
    plan = load_yaml("signal_plans.yaml")["default_plan"]
    for junction in network["junctions"]:
        traci.trafficlight.setProgram(junction["signal"], plan)


def main() -> None:
    settings = load_yaml("settings.yaml")
    network = load_yaml("network.yaml")
    simulation = settings["simulation"]

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", default="normal",
                        choices=load_yaml("scenarios.yaml")["scenarios"])
    parser.add_argument("--seed", type=int, default=simulation["seed"])
    parser.add_argument("--print-every", type=int, default=30,
                        help="kaç saniyede bir yazdırılsın")
    parser.add_argument("--gui", action="store_true", help="SUMO penceresini aç")
    args = parser.parse_args()

    reader = TrafficReader(network, settings["measurement"]["approach_distance"])
    start_sumo(network, simulation, args.scenario, args.seed, args.gui)
    try:
        while traci.simulation.getTime() < simulation["duration"]:
            traci.simulationStep()
            records = reader.read()
            if records[0]["sim_time"] % args.print_every:
                continue
            print(f"\n--- {records[0]['sim_time']:.0f}. saniye ---")
            for r in records:
                speed = "-" if r["mean_speed"] is None else f"{r['mean_speed']:.1f}"
                print(f"{r['junction_id']:<13}{r['approach']:<5} "
                      f"araç={r['vehicle_count']:<3} kuyruk={r['queue_length']:<3} "
                      f"hız={speed:<5} bekleme={r['mean_waiting_time']:<6} "
                      f"doluluk=%{r['occupancy'] * 100:.1f}")
    finally:
        traci.close()


if __name__ == "__main__":
    main()
