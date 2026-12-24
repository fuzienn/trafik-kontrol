"""Deney koşularından karşılaştırma tablolarını ve grafiklerini üretir.

Girdi : results/raw/<EXP_ID>-*/summary.json (trafik) ve ClickHouse (sistem ölçümleri)
Çıktı : results/summary/*.csv, results/summary/tables.md, results/figures/*.png
Kullanım: docker compose run --rm analysis python experiments/analyze.py <EXP_ID>
"""
import csv
import json
import os
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean, stdev

import clickhouse_connect
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RESULTS = Path("results")
SCENARIOS = {"normal": "Normal", "demand_surge": "Ani talep artışı",
             "lane_closure": "Şerit kapanması", "side_surge": "Yan yoldan katılım"}
CONTROLS = {"fixed": "Sabit (dengeli)", "adaptive": "Adaptif", "fixedmain": "Sabit (ana yol öncelikli)"}
COLORS = {"fixed": "#8a94a0", "adaptive": "#e8710a", "fixedmain": "#4a78b5"}
# alan: (başlık, birim, ondalık, küçük olan mı iyi)
METRICS = {"mean_waiting_time": ("Ortalama bekleme", "sn/araç", 1, True),
           "mean_queue": ("Ortalama kuyruk", "araç", 1, True),
           "mean_travel_time": ("Ortalama seyahat süresi", "sn/araç", 1, True),
           "throughput": ("Throughput", "araç", 0, False),
           "mean_speed": ("Ortalama hız", "m/sn", 2, False),
           "mean_stops": ("Duruş sayısı", "duruş/araç", 2, True)}


def load_runs(exp_id):
    runs = defaultdict(dict)  # (senaryo, kontrol) -> {tohum: özet}
    trips = defaultdict(set)
    for folder in sorted((RESULTS / "raw").glob(f"{exp_id}-*")):
        s = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
        control = folder.name[len(exp_id) + 1 + len(s["scenario"]) + 1:].rsplit("-s", 1)[0]
        s["control"], s["run_id"] = control, folder.name
        runs[s["scenario"], control][s["seed"]] = s
        trips[s["scenario"], s["seed"]].add((folder / "trips.xml").read_bytes())
    if not runs:
        sys.exit(f"Koşu bulunamadı: {exp_id}")
    # Adil karşılaştırma: aynı senaryo ve tohumda tüm kontroller aynı araçları kullanmalı.
    different = [k for k, v in trips.items() if len(v) > 1]
    if different:
        sys.exit(f"Rota dosyaları kontroller arasında farklı: {different}")
    seeds = {frozenset(v) for v in runs.values()}
    if len(seeds) > 1:
        sys.exit(f"Tohumlar eksik: { {k: sorted(v) for k, v in runs.items()} }")
    return runs


def stats(runs, scenario, control, metric):
    values = [r[metric] for r in runs[scenario, control].values()]
    return mean(values), stdev(values) if len(values) > 1 else 0.0


def change(new, old):
    return 100 * (new - old) / old if old else float("nan")


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def markdown(header, rows):
    return "\n".join(["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
                     + ["| " + " | ".join(map(str, r)) + " |" for r in rows]) + "\n"


def comparison(runs, scenarios, out):
    rows, md = [], []
    for sc in scenarios:
        for m, (title, unit, dec, lower_better) in METRICS.items():
            (f, fs), (a, as_) = stats(runs, sc, "fixed", m), stats(runs, sc, "adaptive", m)
            pct = change(a, f)
            better = "=" if abs(pct) < 0.05 else ("iyi" if (pct < 0) == lower_better else "kötü")
            rows.append([sc, m, round(f, 3), round(fs, 3), round(a, 3), round(as_, 3), round(pct, 2), better])
            md.append([SCENARIOS[sc], f"{title} ({unit})", f"{f:.{dec}f} ± {fs:.{dec}f}",
                       f"{a:.{dec}f} ± {as_:.{dec}f}", f"{pct:+.1f}%", better])
    write_csv(out / "comparison.csv", ["scenario", "metric", "fixed_mean", "fixed_std", "adaptive_mean",
                                       "adaptive_std", "change_pct", "adaptive_is"], rows)
    return markdown(["Senaryo", "Metrik", "Sabit", "Adaptif", "Değişim", "Adaptif"], md)


def extra_table(runs, scenarios):
    rows = []
    for sc in scenarios:
        w = {c: stats(runs, sc, c, "mean_waiting_time") for c in CONTROLS}
        rows.append([SCENARIOS[sc]] + [f"{v:.1f} ± {s:.1f}" for v, s in w.values()])
    return markdown(["Bekleme (sn/araç)"] + list(CONTROLS.values()), rows)


def system_tables(db, exp_id, out):
    like = {"p": f"{exp_id}-%"}
    lat = db.query("""SELECT scenario, count(), quantileExact(0.5)(latency_ms), quantileExact(0.95)(latency_ms),
        max(latency_ms), avg(dateDiff('ms', produced_at, processed_at)),
        avg(dateDiff('ms', processed_at, decided_at)), avg(dateDiff('ms', decided_at, applied_at))
        FROM plan_changes WHERE run_id LIKE {p:String}
        GROUP BY scenario WITH ROLLUP""", parameters=like).result_rows
    header = ["scenario", "changes", "p50_ms", "p95_ms", "max_ms", "produce_to_spark_ms",
              "spark_to_decision_ms", "decision_to_sumo_ms"]
    lat = sorted(lat, key=lambda r: list(SCENARIOS).index(r[0]) if r[0] else 99)
    write_csv(out / "latency.csv", header, [[r[0] or "all"] + [round(v, 1) for v in r[1:]] for r in lat])
    text = markdown(["Senaryo", "Plan değişikliği", "Ortanca (ms)", "%95 (ms)", "En yüksek (ms)",
                     "SUMO→Spark (ort.)", "Spark→karar (ort.)", "Karar→SUMO (ort.)"],
                    [[SCENARIOS.get(r[0], "Tümü"), r[1]] + [f"{v:.0f}" for v in r[2:]] for r in lat])

    window = db.query("""SELECT min(window_start), max(processed_at), sum(records), uniqExact(run_id),
        uniqExact(run_id, intersection), max(sim_time) FROM intersection_metrics FINAL
        WHERE run_id LIKE {p:String}""", parameters=like).result_rows[0]
    start, end, records, n_runs, series, _ = window
    s = db.query("""SELECT sum(input_rows), avg(processed_rows_per_s), max(input_rows_per_s),
        avg(batch_duration_ms), quantileExact(0.95)(batch_duration_ms),
        dateDiff('ms', min(ts), max(ts)) / 1000 FROM stream_stats
        WHERE input_rows > 0 AND ts BETWEEN {a:DateTime64(3)} AND {b:DateTime64(3)}""",
                 parameters={"a": start, "b": end}).result_rows[0]
    # Süreklilik: her kavşak serisinde son pencereye kadar beklenen ve gelen kayıt sayısı.
    expected = db.query("""SELECT sum(t) FROM (SELECT max(sim_time) AS t FROM intersection_metrics FINAL
        WHERE run_id LIKE {p:String} GROUP BY run_id, intersection)""", parameters=like).result_rows[0][0]
    gaps = db.query("""SELECT countIf(d > w) FROM (SELECT dateDiff('ms', lagInFrame(window_start, 1, window_start)
        OVER (PARTITION BY run_id, intersection ORDER BY window_start ROWS BETWEEN 1 PRECEDING AND CURRENT ROW),
        window_start) AS d, dateDiff('ms', window_start, window_end) AS w
        FROM intersection_metrics FINAL WHERE run_id LIKE {p:String})""", parameters=like).result_rows[0][0]
    rows = [["Koşu / kavşak serisi", f"{n_runs} / {series}"],
            ["İşlenen kayıt", f"{s[0]:,}".replace(",", ".")],
            ["Ortalama akış (kayıt/sn)", f"{s[0] / s[5]:.1f}"],
            ["Spark işleme hızı, ortalama (kayıt/sn)", f"{s[1]:.0f}"],
            ["Mikro grup süresi, ortalama / %95 (ms)", f"{s[3]:.0f} / {s[4]:.0f}"],
            ["Veri sürekliliği (gelen / beklenen kayıt)", f"%{100 * records / expected:.2f}"],
            ["Eksik pencere", gaps]]
    write_csv(out / "stream.csv", ["measure", "value"], rows)
    return text, markdown(["Ölçüm", "Değer"], rows)


def bar_charts(runs, scenarios, figures):
    fig, axes = plt.subplots(2, 3, figsize=(14, 7.5))
    for ax, (m, (title, unit, dec, _)) in zip(axes.flat, METRICS.items()):
        for i, c in enumerate(("fixed", "adaptive")):
            v = [stats(runs, sc, c, m) for sc in scenarios]
            x = [j + (i - 0.5) * 0.38 for j in range(len(scenarios))]
            bars = ax.bar(x, [a for a, _ in v], 0.36, yerr=[b for _, b in v], capsize=3,
                          color=COLORS[c], label=CONTROLS[c], error_kw={"lw": 1, "ecolor": "#444"})
            ax.bar_label(bars, fmt=f"%.{min(dec, 1)}f", fontsize=8, padding=2)
        ax.set_title(f"{title} ({unit})", fontsize=11)
        ax.set_xticks(range(len(scenarios)), [SCENARIOS[s].replace(" ", "\n", 1) for s in scenarios], fontsize=9)
        ax.margins(y=0.15)
    fig.legend(*axes[0, 0].get_legend_handles_labels(), loc="upper center", ncol=2, frameon=False)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(figures / "comparison.png", dpi=150)
    plt.close(fig)


def change_chart(runs, scenarios, figures):
    names = ["mean_waiting_time", "mean_queue", "mean_travel_time", "mean_stops"]
    fig, ax = plt.subplots(figsize=(9, 4.5))
    shades = ["#e8710a", "#f3a35c", "#4a78b5", "#93b3d9"]
    for i, m in enumerate(names):
        v = [change(stats(runs, sc, "adaptive", m)[0], stats(runs, sc, "fixed", m)[0]) for sc in scenarios]
        bars = ax.bar([j + (i - 1.5) * 0.2 for j in range(len(scenarios))], v, 0.19, color=shades[i],
                      label=METRICS[m][0])
        ax.bar_label(bars, fmt="%.0f", fontsize=8, padding=2)
    ax.axhline(0, color="#444", lw=0.8)
    ax.set_xticks(range(len(scenarios)), [SCENARIOS[s] for s in scenarios])
    ax.set_ylabel("Sabit kontrole göre değişim (%)")
    ax.set_title("Adaptif kontrolün etkisi (negatif değer iyileşmedir)", fontsize=11)
    ax.margins(y=0.12)
    ax.legend(frameon=False, ncol=4, fontsize=9, loc="upper center", bbox_to_anchor=(0.5, -0.1))
    fig.tight_layout()
    fig.savefig(figures / "change.png", dpi=150)
    plt.close(fig)


def queue_chart(db, runs, scenarios, figures):
    """Üç kavşağın toplam kuyruğu: tohumların ortalaması, 90 sn (bir sinyal çevrimi) ortalaması."""
    fig, axes = plt.subplots(2, 2, figsize=(13, 7), sharex=True)
    for ax, sc in zip(axes.flat, scenarios):
        for c in ("fixed", "adaptive"):
            ids = [r["run_id"] for r in runs[sc, c].values()]
            rows = db.query("""SELECT b, avg(q) FROM (SELECT run_id, b, sum(qk) AS q FROM
                (SELECT run_id, intersection, intDiv(toUInt32(sim_time) - 1, 90) * 90 + 45 AS b,
                 avg(main_queue + side_queue) AS qk FROM intersection_metrics FINAL
                 WHERE run_id IN {ids:Array(String)} GROUP BY run_id, intersection, b)
                GROUP BY run_id, b) GROUP BY b ORDER BY b""", parameters={"ids": ids}).result_rows
            ax.plot([r[0] for r in rows], [r[1] for r in rows], color=COLORS[c], lw=2, label=CONTROLS[c])
        if sc != "normal":
            ax.axvspan(300, 900, color="#f2c200", alpha=0.15, lw=0, label="Bozulma dönemi")
        ax.set_title(SCENARIOS[sc], fontsize=11)
        ax.set_ylim(bottom=0)
        ax.set_ylabel("Kuyruk (araç)")
    for ax in axes[1]:
        ax.set_xlabel("Simülasyon zamanı (sn)")
    handles, labels = axes.flat[-1].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=3, frameon=False)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(figures / "queue_over_time.png", dpi=150)
    plt.close(fig)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    exp_id = sys.argv[1]
    runs = load_runs(exp_id)
    scenarios = [s for s in SCENARIOS if (s, "fixed") in runs]
    out, figures = RESULTS / "summary", RESULTS / "figures"
    out.mkdir(exist_ok=True)
    figures.mkdir(exist_ok=True)
    plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "font.size": 10})
    db = clickhouse_connect.get_client(
        host=os.environ["CLICKHOUSE_HOST"], port=8123, database=os.environ["CLICKHOUSE_DB"],
        username=os.environ["CLICKHOUSE_USER"], password=os.environ["CLICKHOUSE_PASSWORD"])

    fields = ["run_id", "scenario", "control", "seed", "duration", "vehicles", "unfinished", "steps_behind",
              "failed_deliveries", *METRICS]
    write_csv(out / "runs.csv", fields,
              [[r[f] for f in fields] for k in sorted(runs) for _, r in sorted(runs[k].items())])
    compare = comparison(runs, scenarios, out)
    latency, stream = system_tables(db, exp_id, out)
    n = len(next(iter(runs.values())))
    parts = [f"# Deney sonuçları\n\nDeney: `{exp_id}`. Değerler {n} tohumun ortalaması ± standart sapmasıdır.\n",
             "## Sabit ve adaptif kontrol\n", compare]
    if (scenarios[0], "fixedmain") in runs:
        parts += ["## Ek karşılaştırma: ana yola sürekli öncelik\n", extra_table(runs, scenarios)]
    parts += ["## Uçtan uca gecikme\n", latency, "## Akış\n", stream]
    (out / "tables.md").write_text("\n".join(parts), encoding="utf-8")
    bar_charts(runs, scenarios, figures)
    change_chart(runs, scenarios, figures)
    queue_chart(db, runs, scenarios, figures)
    print("\n".join(parts))


if __name__ == "__main__":
    main()
