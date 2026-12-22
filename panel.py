"""PANEL.md: tum sanal hesaplarin tek sayfalik ozeti. GitHub'da telefondan acilir."""
import glob
import os
from datetime import datetime, timedelta, timezone

import broker
from config import CONFIG

REPO = "https://github.com/erhande27/MultiTrader-AI/actions/workflows/"
BUTTONS = (("Al-sat", "alsat.yml"), ("Haber ekibi", "haber.yml"), ("Takip", "takip.yml"),
           ("Kendi botunu kur", "ozel.yml"), ("Laboratuvar", "lab.yml"))


def accounts():
    fixed = [("Al-sat", "paper_state.json"), ("Haber ekibi", "newsteam_state.json")]
    own = [(os.path.basename(p)[5:-5], p) for p in sorted(glob.glob("ozel_*.json"))]
    return [(n, p) for n, p in fixed + own if os.path.exists(p)]


def row(name, state):
    total = broker.equity(state)
    trades = state["trades"]
    wins = f"{100 * sum(t['pnl'] > 0 for t in trades) / len(trades):.0f}%" if trades else "-"
    change = 100 * (total / CONFIG.starting_capital - 1)
    status = "KILITLI" if state["halted"] else "calisiyor"
    unit = "TL" if name == "Al-sat" else "$"
    return f"| {name} | {total:.2f} {unit} | {change:+.2f}% | {len(state['positions'])} | {len(trades)} | {wins} | {status} |"


def render(items, now=None):
    local = (now or datetime.now(timezone.utc)).astimezone(timezone(timedelta(hours=3)))
    lines = ["# Bot Paneli (SANAL PARA)", f"Guncelleme: {local:%d.%m.%Y %H:%M} (TR)", "",
             "| Bot | Bakiye | Degisim | Acik | Islem | Kazanma | Durum |",
             "|---|---|---|---|---|---|---|"]
    lines += [row(name, state) for name, state in items] or ["| henuz hesap yok | | | | | | |"]
    lines += ["", "## Acik pozisyonlar"]
    opened = [f"- {name}: {s} {'SHORT' if broker.is_short(p) else 'LONG'} giris {p['entry']:.5g}, son {p['last_price']:.5g}, stop {p['stop']:.5g}"
              for name, state in items for s, p in state["positions"].items()]
    lines += opened or ["- yok"]
    lines += ["", "## Son 10 islem"]
    done = sorted(((t["closed"], name, t) for name, state in items for t in state["trades"]),
                  key=lambda x: x[0], reverse=True)[:10]
    lines += [f"- {name}: {t['symbol']} {t['pnl']:+.2f} {'TL' if name == 'Al-sat' else '$'} ({t['reason']})" for _, name, t in done] or ["- yok"]
    lines += ["", "## Calistir"] + [f"- [{label}]({REPO}{file})" for label, file in BUTTONS]
    return "\n".join(lines) + "\n"


def write(path="PANEL.md"):
    items = [(name, broker.load(p)) for name, p in accounts()]
    with open(path, "w", encoding="utf-8") as file:
        file.write(render(items))


if __name__ == "__main__":
    write()
