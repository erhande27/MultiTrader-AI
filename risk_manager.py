"""Risk kurallari. Her alim buradan gecer."""
from config import CONFIG


def update_limits(state, equity, day, cfg=CONFIG):
    """Gunluk baslangici yeniler, zirveyi ve kalici dusus kilidini gunceller."""
    if state["day"] != day:
        state["day"] = day
        # onceki bilinen deger: gece olusan kayip da sayilsin
        state["day_start"] = state["last_equity"]
    state["last_equity"] = equity
    state["peak"] = max(state["peak"], equity)
    if equity <= state["peak"] * (1 - cfg.max_total_drawdown):
        state["halted"] = True


def block_reason(state, equity, cfg=CONFIG):
    if state["halted"]:
        return "Toplam dusus siniri asildi (kalici kilit)"
    if equity <= state["day_start"] * (1 - cfg.max_daily_loss):
        return "Gunluk kayip siniri asildi"
    if len(state["positions"]) >= cfg.max_open_positions:
        return "Acik pozisyon siniri dolu"
    return None


def position_size(equity, cash, price, stop, cfg=CONFIG):
    """Stop calisirsa komisyon ve kayma dahil kayip, risk butcesini asmaz."""
    if not 0 < stop < price:
        return 0.0
    entry = price * (1 + cfg.slippage)
    exit_ = stop * (1 - cfg.slippage)
    # A stop is not a guaranteed fill. Reserve an additional adverse-gap
    # scenario when sizing; this is a stress allowance, not a hard loss cap.
    loss_per_unit = (entry - exit_ + entry * cfg.gap_stress_fraction
                     + (entry + exit_) * cfg.fee_rate)
    by_risk = equity * cfg.risk_per_trade / loss_per_unit
    by_cap = equity * cfg.max_position_fraction / entry
    by_cash = cash / (entry * (1 + cfg.fee_rate))
    return max(0.0, min(by_risk, by_cap, by_cash))
