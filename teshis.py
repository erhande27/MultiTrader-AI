"""Teshis: sinyal gunu, ayni kosulu saglayan SIRADAN gune gore nasil? (salt okunur)"""
import statistics as st

exec(open("kontrol.py").read().split("runs = []")[0])
from ema15 import rsi_series

mean = st.mean
groups = {"sinyal": [], "siradan": []}
for s, rows in data.items():
    closes, atr, rsi = [r[4] for r in rows], atr_series(rows), rsi_series([r[4] for r in rows])
    for name, days in (("sinyal", [i for i in found[s] if flags.get(u.date(rows[i][0]))]), ("siradan", list(pool[s]))):
        for i in days:
            if i + 21 >= len(rows):
                continue
            entry = rows[i + 1][1]
            stop = pool[s][i][0] if i in pool[s] else found[s][i][0]
            groups[name].append({
                "once3": 100 * (closes[i] / closes[i - 3] - 1),
                "gun": 100 * (closes[i] / closes[i - 1] - 1),
                "bosluk": 100 * (entry / closes[i] - 1),
                **{f"s{n}": 100 * (closes[i + n] / entry - 1) for n in (1, 3, 5, 10, 20)},
                "stop_atr": (entry - stop) / atr[i], "rsi": rsi[i]})
for name, rows in groups.items():
    print(f"SONUC {name}: n={len(rows)} " + " ".join(f"{k}={mean(r[k] for r in rows):+.2f}" for k in rows[0]))


def run_exit(chosen, stop_atr, reward):
    out = {}
    for s, days in chosen.items():
        atr = atr_series(data[s])
        out[s] = {i: ((v[0] if stop_atr is None else data[s][i][4] - stop_atr * atr[i]), 0) for i, v in days.items()}
    return out


# Ayni cikis kuraliyla sinyal ve rastgele: fark giristen mi cikistan mi?
for label, stop_atr in (("HullMA stop (mevcut)", None), ("sabit 2 ATR stop", 2.0), ("sabit 3 ATR stop", 3.0)):
    signal = u.per_signal(data, run_exit(found, stop_atr, 3), flags)[0]
    others = []
    for seed in range(10):
        rng = random.Random(seed)
        chosen = {s: {i: pool[s][i] for i in rng.sample(sorted(pool[s]), min(wanted[s], len(pool[s])))} for s in data}
        others.append(mean(t[1] for t in u.per_signal(data, run_exit(chosen, stop_atr, 3), flags)[0]))
    print(f"SONUC cikis {label}: sinyal ortR={mean(t[1] for t in signal):+.3f} rastgele ortR={mean(others):+.3f}")
