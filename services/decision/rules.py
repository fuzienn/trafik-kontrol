"""Eşik tabanlı plan seçimi. Kafka'dan bağımsızdır, tek başına test edilebilir."""

GROUP_NAMES = {"main": "ana yol", "side": "yan yol"}


class IntersectionRules:
    """Bir koşudaki tek bir kavşağın karar durumu."""

    def __init__(self, thresholds):
        high, exit_ = thresholds["density_levels"]["medium"], thresholds["hysteresis"]
        self.enter = (high["max_queue"], high["max_occupancy"])
        self.exit = (exit_["exit_high_queue"], exit_["exit_high_occupancy"])
        control = thresholds["control"]
        self.windows = control["consecutive_windows"]
        self.min_interval = control["min_control_interval_s"]
        self.default = control["default_plan"]
        self.plan = self.default
        self.busy = {"main": False, "side": False}
        self.wanted, self.streak = None, 0
        self.last_change = float("-inf")

    def _update_busy(self, m):
        """Hysteresis: yoğun duruma yüksek eşikten girilir, düşük eşikten çıkılır."""
        for g in self.busy:
            max_queue, max_occ = self.exit if self.busy[g] else self.enter
            self.busy[g] = m[f"{g}_queue"] > max_queue or m[f"{g}_occupancy"] > max_occ

    def _target(self):
        if self.busy["main"] and not self.busy["side"]:
            return "main_priority"
        if self.busy["side"] and not self.busy["main"]:
            return "side_priority"
        return self.default

    def _reason(self, m):
        state = [f"{GROUP_NAMES[g]} {'yoğun' if b else 'normal'} "
                 f"(kuyruk {m[f'{g}_queue']:.1f}, doluluk %{m[f'{g}_occupancy']:.0f})"
                 for g, b in self.busy.items()]
        return f"{self.streak} pencere: " + ", ".join(state)

    def update(self, m):
        """Yeni pencereyi işler; plan değişecekse (plan, gerekçe), değişmeyecekse None döndürür."""
        # Bekleme süresi dolduysa SUMO'nun bildirdiği plan esas alınır (kaybolan komuta karşı).
        waited = m["sim_time"] - self.last_change
        if waited >= self.min_interval:
            self.plan = m["plan"]
        self._update_busy(m)
        target = self._target()
        self.streak = self.streak + 1 if target == self.wanted else 1
        self.wanted = target
        if target == self.plan or self.streak < self.windows or waited < self.min_interval:
            return None
        self.plan, self.last_change = target, m["sim_time"]
        return target, self._reason(m)
