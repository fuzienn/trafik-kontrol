"""SUMO tripinfo çıktısından koşu özeti (bekleme, seyahat süresi, throughput, hız, duruş)."""
import xml.etree.ElementTree as ET


def from_tripinfo(path):
    trips = [t.attrib for t in ET.parse(path).getroot().iter("tripinfo")]
    if not trips:
        raise ValueError(f"Araç kaydı yok: {path}")

    def mean(field):
        return round(sum(float(t[field]) for t in trips) / len(trips), 3)

    # Süre bitmeden ağdan çıkamayan araçların varış zamanı -1'dir; ortalamalara dahildirler.
    finished = sum(float(t["arrival"]) >= 0 for t in trips)
    distance, duration = (sum(float(t[f]) for t in trips) for f in ("routeLength", "duration"))
    return {"vehicles": len(trips), "throughput": finished, "unfinished": len(trips) - finished,
            "mean_waiting_time": mean("waitingTime"), "mean_travel_time": mean("duration"),
            "mean_depart_delay": mean("departDelay"), "mean_stops": mean("waitingCount"),
            "mean_speed": round(distance / duration, 3)}
