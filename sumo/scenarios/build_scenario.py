"""Bir senaryo ve seed için SUMO araç dosyasını ve (varsa) şerit kapatma dosyasını üretir.

Kullanım (repo kökünden):
    python sumo/scenarios/build_scenario.py demand_surge 1 sumo/output/test
"""
import random
import sys
from pathlib import Path

import yaml


def rate_at(flow, t, base, surges):
    """t anındaki talep (araç/saat)."""
    for s in surges:
        if s["flow"] == flow and s["begin"] <= t < s["end"]:
            return s["veh_per_hour"]
    return base[flow]


def departures(flow, base, surges, end, rng):
    """Zamanla değişen hızlı Poisson süreci (thinning yöntemi)."""
    peak = max([base[flow]] + [s["veh_per_hour"] for s in surges if s["flow"] == flow])
    t = 0.0
    while True:
        t += rng.expovariate(peak / 3600)
        if t >= end:
            return
        if rng.random() < rate_at(flow, t, base, surges) / peak:
            yield t


def build(cfg, name, seed, out_dir):
    """Dosyaları yazar; (araç dosyası, ek dosya veya None) döndürür."""
    if name not in cfg["scenarios"]:
        raise ValueError(f"Bilinmeyen senaryo: {name} (var olanlar: {list(cfg['scenarios'])})")
    sc = cfg["scenarios"][name]
    base = {**cfg["base_demand"], **sc.get("base_demand", {})}
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    trips = []
    for flow in cfg["flows"]:
        # Her akışın kendi üreteci var: birindeki değişiklik diğerlerini etkilemez.
        rng = random.Random(f"{seed}-{flow}")
        for i, t in enumerate(departures(flow, base, sc.get("surges", []), cfg["demand_end"], rng)):
            trips.append((t, f"{flow}.{i}", cfg["flows"][flow]))
    trips.sort(key=lambda x: x[0])

    trip_file = out_dir / "trips.xml"
    lines = ["<routes>"]
    lines += [f'    <trip id="{vid}" depart="{t:.2f}" from="{f["from"]}" to="{f["to"]}" '
              'departLane="best" departSpeed="max"/>' for t, vid, f in trips]
    trip_file.write_text("\n".join(lines + ["</routes>"]) + "\n", encoding="utf-8")

    closures = sc.get("closures", [])
    if not closures:
        return trip_file, None
    add_file = out_dir / "closures.add.xml"
    lines = ["<additional>"]
    for i, c in enumerate(closures):
        lines += [f'    <rerouter id="kapatma_{i}" edges="{c["lane"].rsplit("_", 1)[0]}">',
                  f'        <interval begin="{c["begin"]}" end="{c["end"]}">',
                  f'            <closingLaneReroute id="{c["lane"]}" disallow="all"/>',
                  "        </interval>", "    </rerouter>"]
    add_file.write_text("\n".join(lines + ["</additional>"]) + "\n", encoding="utf-8")
    return trip_file, add_file


if __name__ == "__main__":
    with open("config/scenarios.yaml", encoding="utf-8") as f:
        print(*build(yaml.safe_load(f), sys.argv[1], int(sys.argv[2]), sys.argv[3]))
