"""Altin 15 dk (Yahoo GC=F, ~60 gun): long/short sonucu ve rastgele giris kiyasi. Salt okunur."""
import random
import statistics as st

import ema15
import hull
from ema15 import atr_series, rsi_series

rows = ema15.fetch("GC=F")
closes, rsi, atr = [r[4] for r in rows], rsi_series([r[4] for r in rows]), atr_series(rows)
COST = 0.0001
found, pool = [], {1: [], -1: []}
for i in range(100, len(rows) - 1):
    line = hull.hma(closes[i - 40:i + 1])
    now, before = rsi[i], rsi[i - 1]
    a, b = sum(rsi[i - 13:i + 1]) / 14, sum(rsi[i - 14:i]) / 14
    for way in (1, -1):
        if way * (closes[i] - line) > 0:
            stop = line - way * 1.5 * atr[i]
            pool[way].append((i, way, stop))
            if way * (before - b) <= 0 and way * (now - a) > 0:
                found.append((i, way, stop))


def run(signals):
    out, busy = [], 0
    for i, way, stop in sorted(signals):
        entry = rows[i + 1][1]
        risk = way * (entry - stop)
        if i < busy or risk <= 0:
            continue
        target = entry + way * 3 * risk
        for j in range(i + 1, len(rows)):
            o, h, l = rows[j][1:4]
            hit_stop = l <= stop if way == 1 else h >= stop
            hit_target = h >= target if way == 1 else l <= target
            if hit_stop or hit_target:
                price = (min(o, stop) if way == 1 else max(o, stop)) if hit_stop else target
                out.append((way, (way * (price - entry) - COST * (entry + price)) / risk))
                busy = j
                break
        else:
            break
    return out


def text(trades, way=None):
    v = [r for w, r in trades if way in (None, w)]
    return f"n={len(v)} kazanan=%{100 * sum(x > 0 for x in v) / len(v):.0f} ortR={st.mean(v):+.3f} topR={sum(v):+.1f}" if v else "n=0"


real = run(found)
print(f"SONUC veri: {len(rows)} mum, {(rows[-1][0] - rows[0][0]) / 86400:.0f} gun")
for label, way in (("iki tarafli", None), ("yalniz alis", 1), ("yalniz satis", -1)):
    print(f"SONUC {label}: {text(real, way)}")
others = []
for seed in range(40):
    rng = random.Random(seed)
    pick = [x for way in (1, -1) for x in rng.sample(pool[way], sum(f[1] == way for f in found))]
    others.append(st.mean(r for _, r in run(pick)))
mine = st.mean(r for _, r in real)
print(f"SONUC rastgele giris ortR={st.mean(others):+.3f}; stratejiyi gecen {sum(o >= mine for o in others)}/40")
