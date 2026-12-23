"""Opt-in Telegram reporting. No messages are sent unless explicitly enabled."""
import os
import httpx
from .db import connect
from .ranking import rank_backtests

def build_report_text(summary: dict, ranking: dict) -> str:
    lines = [
        "GTSI · Günlük araştırma özeti",
        f"Kaynak: {summary['sources']} | Strateji hipotezi: {summary['strategies']} | Backtest: {summary['backtests']}",
        "",
        "Öne çıkan backtest araştırmaları:",
    ]
    items = ranking.get("items", [])[:3]
    if not items:
        lines.append("Henüz sıralanabilir backtest bulunmuyor.")
    for item in items:
        oos = item.get("out_of_sample") or {}
        lines.append(
            f"#{item['rank']} {item['market']} / {item['symbol']} ({item['timeframe']})"
            f" · {item['status']} · OOS PF: {oos.get('profit_factor', '—')}"
            f" · OOS işlem: {oos.get('closed_trades', 0)}"
        )
    lines += ["", "Bu rapor araştırma bilgisidir; işlem sinyali veya yatırım tavsiyesi değildir."]
    return "\n".join(lines)

def load_report_data():
    with connect() as db:
        sources = db.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
        strategies = db.execute("SELECT COUNT(*) FROM strategies").fetchone()[0]
        backtests = db.execute("SELECT COUNT(*) FROM backtests").fetchone()[0]
        markets = db.execute("SELECT market, COUNT(*) n FROM strategies GROUP BY market").fetchall()
        rows = db.execute(
            "SELECT id,created_at,market,symbol,timeframe,metrics FROM backtests ORDER BY id DESC LIMIT 100"
        ).fetchall()
    summary = {"sources": sources, "strategies": strategies, "backtests": backtests,
               "strategies_by_market": {row["market"]: row["n"] for row in markets}}
    return summary, rank_backtests([dict(row) for row in rows])

def send_telegram_report():
    if os.getenv("GTSI_TELEGRAM_ENABLED", "false").lower() != "true":
        return {"sent": False, "reason": "telegram_reporting_disabled"}
    token = os.getenv("GTSI_TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("GTSI_TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return {"sent": False, "reason": "telegram_credentials_missing"}

    summary, ranking = load_report_data()
    message = build_report_text(summary, ranking)
    response = httpx.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={"chat_id": chat_id, "text": message, "disable_web_page_preview": True},
        timeout=15.0,
    )
    response.raise_for_status()
    payload = response.json()
    if not payload.get("ok"):
        raise RuntimeError("Telegram Bot API rejected the report.")
    return {"sent": True, "message_id": payload.get("result", {}).get("message_id")}
