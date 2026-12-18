"""DEFANS: portfolio and position-risk veto. Paper-only; never places orders."""
import risk_manager


def review(state, equity, price, stop, cfg):
    """Veto entries that breach portfolio limits or exceed the risk budget."""
    reason = risk_manager.block_reason(state, equity, cfg)
    if reason:
        return {"approved": False, "reason": f"Defans: {reason}", "risk_amount": 0.0}

    if price <= 0 or stop <= 0 or stop >= price:
        return {"approved": False, "reason": "Defans: gecersiz giris/stop seviyesi", "risk_amount": 0.0}

    qty = risk_manager.position_size(equity, state["cash"], price, stop, cfg)
    if qty <= 0:
        return {"approved": False, "reason": "Defans: risk butcesi veya nakit yetersiz", "risk_amount": 0.0}

    entry = price * (1 + cfg.slippage)
    exit_price = stop * (1 - cfg.slippage)
    # Match the sizing formula: a stop can gap through its trigger price.
    loss_per_unit = (entry - exit_price + entry * cfg.gap_stress_fraction
                     + (entry + exit_price) * cfg.fee_rate)
    risk_amount = qty * loss_per_unit
    risk_limit = equity * cfg.risk_per_trade
    if risk_amount > risk_limit + max(1e-9, risk_limit * 1e-9):
        return {
            "approved": False,
            "reason": "Defans: hesaplanan zarar risk butcesini asiyor",
            "risk_amount": round(risk_amount, 4),
        }

    return {
        "approved": True,
        "reason": "Defans: portfoy limitleri ve pozisyon riski uygun",
        "risk_amount": round(risk_amount, 4),
        "risk_limit": round(risk_limit, 4),
    }
