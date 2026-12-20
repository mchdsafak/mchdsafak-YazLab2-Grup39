"""signal_plans.yaml'daki planlardan SUMO ışık programları üretir.

Ağdaki faz yapısı (hangi şeridin hangi fazda yeşil olduğu) aynen korunur, yalnızca
yeşil süreleri değişir. Her plan SUMO'ya ayrı bir program olarak yüklenir; plan
değiştirmek traci.trafficlight.setProgram ile tek satırdır.

Örnek: python simulation/signal_plans.py
"""
from xml.sax.saxutils import quoteattr

import sumolib

from generate_routes import ROOT, load_yaml

PLANS_FILE = ROOT / "simulation" / "network" / "signal_plans.add.xml"


def phase_group(state: str, main_links: set[int]) -> str | None:
    """Yeşil fazın ana yola mı yan yola mı ait olduğunu bulur; sarı ve kırmızıda None."""
    if "y" in state.lower() or "g" not in state.lower():
        return None
    green = {i for i, light in enumerate(state) if light in "Gg"}
    return "main" if len(green & main_links) > len(green - main_links) else "side"


def build_programs(network: dict, config: dict) -> list[str]:
    """Her kavşak ve plan için <tlLogic> satırlarını üretir."""
    net = sumolib.net.readNet(str(ROOT / network["files"]["net"]), withPrograms=True)
    lines = []
    for junction in network["junctions"]:
        tls = net.getTLS(junction["signal"])
        main_links = {index for lane, _, index in tls.getConnections()
                      if lane.getEdge().getName() == network["main_road"]}
        phases = list(tls.getPrograms().values())[0].getPhases()

        for plan, greens in config["junctions"][junction["id"]].items():
            if sum(greens.values()) != config["cycle_green"]:
                raise SystemExit(f"{junction['id']}/{plan}: yeşil toplamı "
                                 f"{config['cycle_green']} olmalı")
            if min(greens.values()) < config["min_green"]:
                raise SystemExit(f"{junction['id']}/{plan}: yeşil {config['min_green']} "
                                 f"sn'den kısa olamaz")
            lines.append(f'  <tlLogic id={quoteattr(junction["signal"])} '
                         f'programID="{plan}" offset="0" type="static">')
            for phase in phases:
                group = phase_group(phase.state, main_links)
                duration = greens[group] if group else phase.duration
                lines.append(f'    <phase duration="{duration:g}" state="{phase.state}"/>')
            lines.append("  </tlLogic>")
    return lines


def main() -> None:
    lines = build_programs(load_yaml("network.yaml"), load_yaml("signal_plans.yaml"))
    PLANS_FILE.write_text("\n".join(["<additional>", *lines, "</additional>", ""]),
                          encoding="utf-8", newline="\n")
    print(f"{PLANS_FILE.name}: {sum('<tlLogic' in line for line in lines)} program")


if __name__ == "__main__":
    main()
