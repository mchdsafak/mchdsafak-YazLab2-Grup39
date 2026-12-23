"""Sabit ve adaptif koşuları karşılaştırır: özet tablo (CSV, Markdown) ve grafikler.

Yalnızca iki kontrolü de tamamlanmış seed'ler kullanılır; böylece iki ortalama
aynı trafiğe dayanır.

Örnek: python scripts/compare_results.py
"""
import csv
import json
import statistics
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "simulation"))
from generate_routes import load_yaml  # noqa: E402

# anahtar: (başlık, birim, yüksek değer mi iyi)
METRICS = {
    "mean_waiting_time": ("Bekleme süresi", "sn", False),
    "mean_queue": ("Kuyruk uzunluğu", "araç", False),
    "mean_travel_time": ("Seyahat süresi", "sn", False),
    "throughput_per_hour": ("Throughput", "araç/saat", True),
    "mean_speed": ("Ortalama hız", "m/s", True),
    "mean_stops": ("Duruş sayısı", "duruş/araç", False),
}
SCENARIOS = {"normal": "Normal", "main_surge": "Ana yol yoğun", "side_surge": "Yan yol yoğun"}
CONTROLS = {"fixed": ("Sabit", "#257de0"), "adaptive": ("Adaptif", "#f47230")}


def load_summaries(folder: Path) -> dict:
    """{senaryo: {kontrol: {seed: özet}}}; yalnızca iki kontrolde de bulunan seed'ler."""
    runs = {}
    for path in sorted(folder.glob("*/summary.json")):
        s = json.loads(path.read_text(encoding="utf-8"))
        runs.setdefault(s["scenario"], {c: {} for c in CONTROLS})[s["control"]][s["seed"]] = s
    paired = {}
    for scenario in sorted(runs, key=lambda s: (s not in SCENARIOS, list(SCENARIOS).index(s)
                                               if s in SCENARIOS else 0)):
        controls = runs[scenario]
        seeds = set(controls["fixed"]) & set(controls["adaptive"])
        unmatched = (set(controls["fixed"]) | set(controls["adaptive"])) - seeds
        if unmatched:
            print(f"UYARI: {scenario} seed {sorted(unmatched)} eşi olmadığı için kullanılmadı")
        if len(seeds) < 3:
            print(f"UYARI: {scenario} için {len(seeds)} seed var, en az 3 gerekli")
        durations = {r["sim_seconds"] for c in controls.values() for q, r in c.items() if q in seeds}
        if len(durations) > 1:
            raise SystemExit(f"{scenario}: koşu süreleri farklı {sorted(durations)}, karşılaştırılamaz")
        if seeds:
            paired[scenario] = {c: {q: controls[c][q] for q in sorted(seeds)} for c in CONTROLS}
    return paired


def compare(values: dict, higher_is_better: bool) -> dict:
    """İki kontrolün ortalama, standart sapma ve yüzde değişimi."""
    result = {"n": len(values["fixed"])}
    for control, numbers in values.items():
        result[f"{control}_mean"] = statistics.fmean(numbers)
        result[f"{control}_std"] = statistics.stdev(numbers) if len(numbers) > 1 else 0.0
    base = result["fixed_mean"]
    change = (result["adaptive_mean"] - base) / base * 100 if base else 0.0
    result["change_percent"] = change
    result["improvement_percent"] = change if higher_is_better else 0.0 - change
    return result


def build_rows(runs: dict) -> list[dict]:
    return [
        {"scenario": scenario, "metric": metric, "unit": unit,
         **compare({c: [r["traffic"][metric] for r in controls[c].values()] for c in CONTROLS},
                   higher)}
        for scenario, controls in runs.items()
        for metric, (_, unit, higher) in METRICS.items()
    ]


def markdown(rows: list[dict], runs: dict) -> str:
    lines = ["# Sabit ve adaptif kontrol karşılaştırması", "",
             "Değerler seed'lerin ortalaması ± standart sapmasıdır. İyileşme pozitifse adaptif "
             "kontrol daha iyidir.", "",
             "| Senaryo | Metrik | Sabit | Adaptif | Değişim | İyileşme | Koşu |",
             "|---|---|---|---|---|---|---|"]
    for r in rows:
        title = METRICS[r["metric"]][0]
        lines.append(
            f"| {SCENARIOS.get(r['scenario'], r['scenario'])} | {title} ({r['unit']}) "
            f"| {r['fixed_mean']:.2f} ± {r['fixed_std']:.2f} "
            f"| {r['adaptive_mean']:.2f} ± {r['adaptive_std']:.2f} "
            f"| %{r['change_percent']:+.1f} | %{r['improvement_percent']:+.1f} | {r['n']}+{r['n']} |")

    lines += ["", "## Sistem", "",
              "Karar gecikmesi: son ölçümden kararın simülasyona ulaşmasına kadar. Uçtan uca: "
              "ışığın güvenle değiştiği ana kadar.", "",
              "| Senaryo | Uygulanan karar | Karar gecikmesi (sn) | Uçtan uca (sn) "
              "| Mesaj/sn (koşu başına) |", "|---|---|---|---|---|"]
    for scenario, controls in runs.items():
        systems = [r["system"] for r in controls["adaptive"].values()]
        count = sum(s["applied_decisions"] for s in systems)

        def average(key: str) -> str:
            # Koşulara değil kararlara göre ortalama
            total = sum(s[key] * s["applied_decisions"] for s in systems if s["applied_decisions"])
            return f"{total / count:.2f}" if count else "-"

        rate = statistics.fmean(s["messages_per_second"] for s in systems)
        lines.append(f"| {SCENARIOS.get(scenario, scenario)} | {count} "
                     f"| {average('mean_delivery_latency')} "
                     f"| {average('mean_end_to_end_latency')} | {rate:.1f} |")
    return "\n".join(lines) + "\n"


def draw(rows: list[dict], target: Path) -> None:
    """Her metrik kendi ekseninde; çubuk ortalama, çizgi standart sapma."""
    plt.rcParams.update({"font.size": 9, "text.color": "#191919", "axes.edgecolor": "#c2c2c2",
                         "xtick.color": "#666666", "ytick.color": "#666666"})
    figure, axes = plt.subplots(2, 3, figsize=(12, 6.8))
    for axis, (metric, (title, unit, higher)) in zip(axes.flat, METRICS.items()):
        selected = [r for r in rows if r["metric"] == metric]
        for offset, (control, (label, color)) in zip((-0.19, 0.19), CONTROLS.items()):
            means = [r[f"{control}_mean"] for r in selected]
            errors = [r[f"{control}_std"] for r in selected]
            places = [i + offset for i in range(len(selected))]
            axis.bar(places, means, 0.35, color=color, label=label, zorder=2)
            axis.errorbar(places, means, errors, fmt="none", ecolor="#191919",
                          elinewidth=1, capsize=3, zorder=3)
            for x, value, error in zip(places, means, errors):
                axis.annotate(f"{value:.0f}" if value >= 100 else f"{value:.1f}",
                              (x, value + error), xytext=(0, 3), textcoords="offset points",
                              ha="center", fontsize=8)
        axis.set_title(f"{title} ({unit})", loc="left", fontsize=10, fontweight="bold")
        axis.set_title("yüksek iyi" if higher else "düşük iyi", loc="right",
                       fontsize=8, color="#666666")
        axis.set_xticks(range(len(selected)),
                        [SCENARIOS.get(r["scenario"], r["scenario"]) for r in selected])
        axis.grid(axis="y", color="#e7e7e7", linewidth=0.8, zorder=0)
        axis.tick_params(length=0)
        axis.spines[["top", "right", "left"]].set_visible(False)
        axis.margins(y=0.15)
        axis.set_ylim(bottom=0)
    counts = sorted({r["n"] for r in rows})
    figure.legend(*axes.flat[0].get_legend_handles_labels(), loc="upper right", ncols=2,
                  frameon=False)
    figure.suptitle("Sabit ve adaptif kontrol  |  ortalama ± standart sapma, "
                    f"seed sayısı: {', '.join(map(str, counts))}", x=0.01, ha="left", fontsize=12)
    figure.tight_layout(rect=(0, 0, 1, 0.97), h_pad=2)
    figure.savefig(target, dpi=160, facecolor="white")
    plt.close(figure)


def main() -> None:
    folder = ROOT / load_yaml("settings.yaml")["results_dir"]
    runs = load_summaries(folder)
    if not runs:
        raise SystemExit("Eşleşen koşu yok. Önce: python scripts/run_experiments.py")
    rows = build_rows(runs)
    with (folder / "comparison.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    text = markdown(rows, runs)
    (folder / "comparison.md").write_text(text, encoding="utf-8")
    draw(rows, folder / "comparison.png")
    print(text)
    print(f"Yazıldı: {folder.relative_to(ROOT).as_posix()}/comparison.csv, .md, .png")


if __name__ == "__main__":
    main()
