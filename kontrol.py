"""Kontrol: RSI kesisimi yerine RASTGELE gun (ayni hisse, ayni sayi, fiyat>HullMA ve endeks filtresi ayni)."""
import random
import statistics

import hull
import uzun_test as u
from ema15 import atr_series

index = u.clean_jumps(u.fetch("XU030.IS"), index=True)
flags = u.index_flags(index)
data = {}
for name in u.NAMES:
    rows = u.clean_jumps(u.fetch(name + ".IS"))
    if len(rows) > 500:
        data[name] = rows
found = {s: u.signals(r) for s, r in data.items()}
pool = {}
for s, rows in data.items():
    closes, atr = [r[4] for r in rows], atr_series(rows)
    pool[s] = {}
    for i in range(220, len(rows)):
        line = hull.hma(closes[i - 40:i + 1])
        if closes[i] > line and atr[i] > 0 and flags.get(u.date(rows[i][0])):
            pool[s][i] = (line - 1.5 * atr[i], 0)
wanted = {s: sum(bool(flags.get(u.date(data[s][i][0]))) for i in found[s]) for s in data}
real, _ = u.per_signal(data, found, flags)


def stats(trades, since=0, until=9999):
    part = [t for t in trades if since <= t[0] <= until]
    return statistics.mean(t[1] for t in part), statistics.mean(t[2] for t in part), len(part)


runs = []
for seed in range(40):
    rng = random.Random(seed)
    chosen = {s: {i: pool[s][i] for i in rng.sample(sorted(pool[s]), min(wanted[s], len(pool[s])))} for s in data}
    runs.append(u.per_signal(data, chosen, flags)[0])
for label, a, b in (("tum donem", 0, 9999), ("2010-2017", 0, 2017), ("2018-2026", 2018, 9999)):
    mine = stats(real, a, b)
    other = [stats(r, a, b) for r in runs]
    values = sorted(x[0] for x in other)
    print(f"SONUC kontrol {label}: strateji ortR={mine[0]:+.3f} net=%{mine[1]:+.2f} n={mine[2]} | rastgele ortR="
          f"{statistics.mean(values):+.3f} (en dusuk {values[0]:+.3f}, en yuksek {values[-1]:+.3f}) "
          f"net=%{statistics.mean(x[1] for x in other):+.2f} n={statistics.mean(x[2] for x in other):.0f} "
          f"| stratejiyi gecen {sum(v >= mine[0] for v in values)}/{len(values)}")
