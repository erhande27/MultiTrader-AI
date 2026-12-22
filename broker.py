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
    return state["cash"] + sum(p["qty"] * unit_value(p, p["last_price"]) for p in state["positions"].values())


def is_short(position):
    return position.get("side") == "short"


def unit_value(position, price):
    """Short: ayrilan teminat (giris) + fiyat dususunden kazanc."""
    return 2 * position["entry"] - price if is_short(position) else price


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
    state["positions"][symbol] = {
        "qty": qty, "entry": fill, "fee": fee, "stop": stop,
        "target": price + cfg.reward_ratio * (price - stop),
        "planned_risk": planned_risk,
        "last_price": price, "opened": candle_time, "checked": candle_time}
    state["last_entry"][symbol] = candle_time
    return state["positions"][symbol]


def open_at_stop(state, symbol, side, price, stop, candle_time, cfg=CONFIG):
    """Stop seviyesi disaridan verilen long/short pozisyon; hedef = riskin reward_ratio kati."""
    if symbol in state["positions"]:
        return None
    total = equity(state)
    if risk_manager.block_reason(state, total, cfg):
        return None
    way = 1 if side == "long" else -1
    qty = risk_manager.position_size(total, state["cash"], price, stop, cfg, side)
    target = price + way * cfg.reward_ratio * abs(price - stop)
    if qty * price < 5 or target <= 0:
        return None
    fill = price * (1 + way * cfg.slippage)
    fee = qty * fill * cfg.fee_rate
    state["cash"] -= qty * fill + fee
    stop_fill = stop * (1 - way * cfg.slippage)
    planned_risk = qty * (way * (fill - stop_fill) + (fill + stop_fill) * cfg.fee_rate)
    state["positions"][symbol] = {
        "side": side, "qty": qty, "entry": fill, "fee": fee, "stop": stop, "target": target,
        "planned_risk": planned_risk, "last_price": price,
        "opened": candle_time, "checked": candle_time}
    return state["positions"][symbol]


def sell(state, symbol, price, reason, when, cfg=CONFIG):
    """Pozisyonu kapatir (long: satar, short: geri alir)."""
    p = state["positions"].pop(symbol)
    way = -1 if is_short(p) else 1
    fill = price * (1 - way * cfg.slippage)
    fee = p["qty"] * fill * cfg.fee_rate
    state["cash"] += p["qty"] * unit_value(p, fill) - fee
    pnl = way * p["qty"] * (fill - p["entry"]) - fee - p["fee"]
    stop_gap_pct = (max(0.0, way * (p["stop"] - price) / p["stop"] * 100)
                    if reason == "STOP" and p["stop"] > 0 else 0.0)
    trade = {"symbol": symbol, "side": p.get("side", "long"), "entry": p["entry"], "exit": fill, "qty": p["qty"],
             "stop": p["stop"], "target": p["target"],
             "planned_risk": p.get("planned_risk", 0.0),
             "realized_r": pnl / p["planned_risk"] if p.get("planned_risk", 0.0) > 0 else 0.0,
             "stop_gap_pct": stop_gap_pct, "pnl": pnl,
             "reason": reason, "opened": p["opened"], "closed": when}
    state["trades"].append(trade)
    return trade


def exit_price(position, candle):
    """Stop/kar-al kontrolu. Ikisi ayni mumdaysa kotu senaryo (stop) sayilir."""
    _, opening, high, low, _ = candle
    if is_short(position):
        if high >= position["stop"]:
            return max(opening, position["stop"]), "STOP"
        if low <= position["target"]:
            return min(opening, position["target"]), "KAR_AL"
        return None
    if low <= position["stop"]:
        return min(opening, position["stop"]), "STOP"
    if high >= position["target"]:
        return max(opening, position["target"]), "KAR_AL"
    return None
