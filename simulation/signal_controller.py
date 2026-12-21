"""Karar servisinden gelen planı sarı ışığı atlamadan uygular.

SUMO plan değişince yeni planın o saniyedeki fazına atlar. Yanlış anda yapılırsa
yeşil, sarı yanmadan kırmızıya dönebilir. Bu yüzden yeni planın ışıkları şu
ankiyle aynı olana kadar beklenir (en çok yaklaşık bir devre).
"""
import traci


def state_at(phases, time: float) -> str:
    """Programın verilen simülasyon anındaki ışık dizisi (offset 0)."""
    position = time % sum(phase.duration for phase in phases)
    for phase in phases:
        if position < phase.duration:
            return phase.state
        position -= phase.duration
    return phases[-1].state


class SignalController:
    def __init__(self, network: dict):
        self.signals = {j["id"]: j["signal"] for j in network["junctions"]}
        self.programs = {
            signal: {logic.programID: logic.phases
                     for logic in traci.trafficlight.getAllProgramLogics(signal)}
            for signal in self.signals.values()
        }
        self.waiting = {}  # kavşak -> uygulanmayı bekleyen karar

    def request(self, decision: dict) -> None:
        self.waiting[decision["junction_id"]] = decision

    def step(self) -> list[dict]:
        """Her simülasyon adımından sonra çağrılır; bu adımda uygulanan kararları döndürür."""
        applied = []
        time = traci.simulation.getTime()
        for junction, decision in list(self.waiting.items()):
            signal = self.signals[junction]
            phases = self.programs[signal][decision["signal_plan"]]
            if state_at(phases, time) == traci.trafficlight.getRedYellowGreenState(signal):
                traci.trafficlight.setProgram(signal, decision["signal_plan"])
                applied.append(self.waiting.pop(junction))
        return applied
