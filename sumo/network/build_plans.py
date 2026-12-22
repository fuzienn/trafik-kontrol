"""config/network.yaml içindeki sinyal planlarından SUMO tlLogic dosyası üretir.

Kullanım (repo kökünden): python sumo/network/build_plans.py
"""
import sys
from xml.sax.saxutils import quoteattr

import sumolib
import yaml

CONFIG = sys.argv[1] if len(sys.argv) > 1 else "config/network.yaml"


def green_group(state, links, main, side):
    """Fazın 'main' mi 'side' mı olduğunu, öncelikli yeşil (G) alan yollardan bulur.

    Sarı/kırmızı fazlarda None döner.
    """
    if "y" in state.lower() or "G" not in state:
        return None
    edges = {links[i] for i, s in enumerate(state) if s == "G"}
    if edges & main and edges & side:
        raise ValueError(f"Faz hem ana hem yan yola yeşil veriyor: {state}")
    if edges & main:
        return "main_green"
    if edges & side:
        return "side_green"
    raise ValueError(f"Faz tanımlı bir yola ait değil: {state}")


def main():
    with open(CONFIG, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    net = sumolib.net.readNet(cfg["net_file"], withPrograms=True)

    out = ["<additional>"]
    for key, k in cfg["intersections"].items():
        tls = net.getTLS(k["tls_id"])
        links = {idx: a.getEdge().getID() for a, _, idx in tls.getConnections()}
        main_e, side_e = set(k["main_edges"]), set(k["side_edges"])
        unknown = set(links.values()) ^ (main_e | side_e)
        if unknown:
            raise ValueError(f"{key}: yaklaşım yolları ağla uyuşmuyor: {unknown}")
        phases = next(iter(tls.getPrograms().values())).getPhases()
        groups = [green_group(p.state, links, main_e, side_e) for p in phases]
        if sorted(g for g in groups if g) != ["main_green", "side_green"]:
            raise ValueError(f"{key}: bir ana ve bir yan yeşil faz bekleniyordu: {groups}")

        for plan, greens in cfg["signal_plans"].items():
            out.append(f'    <tlLogic id={quoteattr(k["tls_id"])} type="static" '
                       f'programID="{plan}" offset="0">')
            for p, g in zip(phases, groups):
                dur = greens[g] if g else int(p.duration)
                out.append(f'        <phase duration="{dur}" state="{p.state}"/>')
            out.append("    </tlLogic>")
    out.append("</additional>")

    with open(cfg["plans_file"], "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    print(f'{cfg["plans_file"]} yazıldı')


if __name__ == "__main__":
    main()
