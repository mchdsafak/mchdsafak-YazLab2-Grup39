"""Eşik tabanlı karar mantığı. Kafka'dan bağımsızdır, tek başına denenebilir.

Her kavşak için sırasıyla:
  1. Son bir devrenin ortalama kuyruğu hesaplanır (ana ve yan yol ayrı).
  2. Ortalama; low, medium veya high düzeyine çevrilir (histerezisli).
  3. Yalnızca bir yön "high" ise ona öncelik istenir; aksi halde sabit plan.
  4. Aynı istek art arda N pencere sürer ve son karardan yeterince zaman
     geçmişse plan değişir.
"""
from collections import deque
from datetime import datetime, timezone

LEVELS = ["low", "medium", "high"]
APPROACHES = ("main", "side")


def parse_time(text: str) -> datetime:
    """ISO zamanı okur; saat dilimi yazılmamışsa UTC kabul eder."""
    time = datetime.fromisoformat(text)
    return time if time.tzinfo else time.replace(tzinfo=timezone.utc)


def next_level(value: float, current: str, thresholds: dict, exit_ratio: float) -> str:
    """Çıkarken eşiğin kendisi, inerken eşiğin exit_ratio katı kullanılır."""
    level = "low"
    for name in LEVELS[1:]:
        limit = thresholds[name]
        if LEVELS.index(current) >= LEVELS.index(name):
            limit *= exit_ratio
        if value >= limit:
            level = name
    return level


class JunctionState:
    """Bir kavşağın karar vermek için hatırlanması gereken durumu."""

    def __init__(self, config: dict):
        self.queues = {a: deque(maxlen=config["smoothing_windows"]) for a in APPROACHES}
        self.levels = dict.fromkeys(APPROACHES, "low")
        self.plan = config["plans"]["none"]
        self.wanted = self.plan
        self.streak = 0            # wanted planı kaç penceredir üst üste isteniyor
        self.last_window = None    # işlenen son pencerenin başlangıcı
        self.last_change = None
        self.pending = {}          # iki kolu da gelmemiş pencereler


class DecisionEngine:
    def __init__(self, config: dict):
        self.config = config
        self.states = {}

    def process(self, metric: dict) -> dict | None:
        """Bir traffic.metrics kaydını işler; plan değişecekse kararı döndürür."""
        if metric["record_count"] < self.config["min_records"]:
            return None
        key = (metric["run_id"], metric["junction_id"])
        start = parse_time(metric["window_start"])
        state = self.states.get(key)
        if state and state.last_window:
            gap = (start - state.last_window).total_seconds()
            if gap <= 0:
                return None  # Spark aynı pencereyi yeniden gönderdi
            if gap > self.config["reset_gap"]:
                state = None
        if state is None:
            state = self.states[key] = JunctionState(self.config)

        # Karar için aynı pencerenin iki kolu da gerekli
        window = state.pending.setdefault(start, {})
        window[metric["approach"]] = metric
        if len(window) < len(APPROACHES):
            return None
        state.last_window = start
        state.pending = {t: w for t, w in state.pending.items() if t > start}
        return self._decide(key, state, window)

    def _decide(self, key: tuple, state: JunctionState, window: dict) -> dict | None:
        config = self.config
        averages = {}
        for approach in APPROACHES:
            queue = state.queues[approach]
            queue.append(window[approach]["avg_queue_length"])
            averages[approach] = sum(queue) / len(queue)
        if len(state.queues["main"]) < config["smoothing_windows"]:
            return None  # henüz tam bir devre görülmedi

        for approach in APPROACHES:
            state.levels[approach] = next_level(
                averages[approach], state.levels[approach],
                config["thresholds"][approach], config["exit_ratio"])

        wanted = self._wanted_plan(state)
        state.streak = state.streak + 1 if wanted == state.wanted else 1
        state.wanted = wanted

        now = parse_time(window["main"]["window_end"])
        waited = (state.last_change is None or (now - state.last_change).total_seconds()
                  >= config["min_control_interval"])
        if wanted == state.plan or state.streak < config["consecutive_windows"] or not waited:
            return None

        previous, state.plan, state.last_change = state.plan, wanted, now
        return {
            "run_id": key[0],
            "junction_id": key[1],
            "signal_plan": wanted,
            "previous_plan": previous,
            "main_level": state.levels["main"],
            "side_level": state.levels["side"],
            "reason": f"{state.streak} pencere üst üste: "
                      f"ana yol {state.levels['main']} ({averages['main']:.1f} araç), "
                      f"yan yol {state.levels['side']} ({averages['side']:.1f} araç)",
            "last_produced_at": max(parse_time(m["last_produced_at"])
                                    for m in window.values()).isoformat(timespec="milliseconds"),
        }

    def _wanted_plan(self, state: JunctionState) -> str:
        plans = self.config["plans"]
        high = [a for a in APPROACHES if state.levels[a] == "high"]
        if len(high) == 1:
            return plans[high[0]]
        # İki yön de yoğunsa veya ikisi de değilse dengeli plan en doğrusu
        return plans["none"]
