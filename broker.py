"""Sanal broker. Gercek emir gonderen hicbir kod yoktur."""
import json
import os

import risk_manager
from config import CONFIG


def new_state(cfg=CONFIG):
    c = cfg.starting_capital
    return {"cash": c, "positions": {}, "trades": [], "day": "", "day_start": c,
            "last_equity": c, "peak": c, "halted": False, "last_entry": {}, "cooldown": {}}


def load(path, cfg=CONFIG):
    if not os.path.exists(path):
        return new_state(cfg)
    # Bozuk dosya sessizce sifirlanmaz; hata verip durur.
    with open(path, encoding="utf-8") as f:
        state = json.load(f)
    missing = set(new_state(cfg)) - set(state)
    if missing:
        raise RuntimeError(f"{path} eksik alanlar: {missing}")
    return state


def save(state, path):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
    os.replace(path + ".tmp", path)


def equity(state):
    return state["cash"] + sum(p["qty"] * p["last_price"] for p in state["positions"].values())


def buy(state, symbol, price, atr, candle_time, cfg=CONFIG):
    if symbol in state["positions"] or state["last_entry"].get(symbol) == candle_time:
        return None
    total = equity(state)
    if risk_manager.block_reason(state, total, cfg):
        return None
    stop = price - cfg.atr_stop * atr
    qty = risk_manager.position_size(total, state["cash"], price, stop, cfg)
    if qty * price < 5:  # cok kucuk islem
        return None
    fill = price * (1 + cfg.slippage)
    fee = qty * fill * cfg.fee_rate
    state["cash"] -= qty * fill + fee
    stop_fill = stop * (1 - cfg.slippage)
    planned_risk = qty * (fill - stop_fill + (fill + stop_fill) * cfg.fee_rate)
    gap_stress_risk = qty * (fill - stop_fill + fill * cfg.gap_stress_fraction
                             + (fill + stop_fill) * cfg.fee_rate)
    state["positions"][symbol] = {
        "qty": qty, "entry": fill, "fee": fee, "stop": stop,
        "target": price + cfg.reward_ratio * (price - stop),
        "planned_risk": planned_risk,
        "gap_stress_risk": gap_stress_risk,
        "last_price": price, "opened": candle_time, "checked": candle_time}
    state["last_entry"][symbol] = candle_time
    return state["positions"][symbol]


def sell(state, symbol, price, reason, when, cfg=CONFIG):
    p = state["positions"].pop(symbol)
    fill = price * (1 - cfg.slippage)
    fee = p["qty"] * fill * cfg.fee_rate
    state["cash"] += p["qty"] * fill - fee
    pnl = p["qty"] * (fill - p["entry"]) - fee - p["fee"]
    stop_gap_pct = (max(0.0, (p["stop"] - price) / p["stop"] * 100)
                    if reason == "STOP" and p["stop"] > 0 else 0.0)
    trade = {"symbol": symbol, "entry": p["entry"], "exit": fill, "qty": p["qty"],
             "stop": p["stop"], "target": p["target"],
             "planned_risk": p.get("planned_risk", 0.0),
             "gap_stress_risk": p.get("gap_stress_risk", 0.0),
             "realized_r": pnl / p["planned_risk"] if p.get("planned_risk", 0.0) > 0 else 0.0,
             "stop_gap_pct": stop_gap_pct, "pnl": pnl,
             "hourly_path": list(p.get("hourly_path", [])),
             "reason": reason, "opened": p["opened"], "closed": when}
    state["trades"].append(trade)
    return trade


def exit_price(position, candle):
    """Stop/kar-al kontrolu. Ikisi ayni mumdaysa kotu senaryo (stop) sayilir."""
    _, opening, high, low, _ = candle
    if low <= position["stop"]:
        return min(opening, position["stop"]), "STOP"
    if high >= position["target"]:
        return max(opening, position["target"]), "KAR_AL"
    return None
