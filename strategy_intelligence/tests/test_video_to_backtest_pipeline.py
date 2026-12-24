"""Synthetic contract test for the video-claim -> strategy -> independent-backtest path.

This deliberately uses synthetic text and synthetic OHLC bars. It is not a real
provider sample and must never be presented as market evidence.
"""
import math
from fastapi.testclient import TestClient
from app import db, main


def make_bars(n=180):
    bars = []
    previous = 100.0
    for i in range(n):
        close = 100.0 + 0.035 * i + 2.2 * math.sin(i / 6.0)
        bars.append({
            "timestamp": f"2026-01-{1 + i // 24:02d}T{i % 24:02d}:00:00+00:00",
            "open": previous,
            "high": max(previous, close) + 0.8,
            "low": min(previous, close) - 0.8,
            "close": close,
            "volume": 1000.0,
        })
        previous = close
    return bars


def test_synthetic_video_claim_to_independent_backtest_path(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "video-to-backtest.sqlite3")

    with TestClient(main.app) as client:
        ingested = client.post("/sources/ingest", json={
            "platform": "synthetic_test_fixture",
            "url": "https://example.invalid/synthetic-trading-video",
            "title": "Synthetic XAUUSD breakout profit claim",
            "language": "en",
            "market": "gold",
            "text": (
                "Synthetic test only: XAUUSD gold trading made $250 profit. "
                "A 1h breakout entry uses RSI confirmation and an ATR stop loss; "
                "take profit at 2R. This is fabricated test text, not a creator claim."
            ),
        })
        assert ingested.status_code == 200
        source = ingested.json()
        assert source["accepted"] is True
        assert source["ingestion_route"] == "user_submitted_unverified"
        assert source["authorization_reference"] is None
        assert source["video_assessment"]["content_type"] == "profit_claim_video"
        assert source["video_assessment"]["verified_profit"] is False
        assert "breakout" in source["strategy_families"]

        evidence = client.get("/sources/evidence?content_type=profit_claim_video")
        assert evidence.status_code == 200
        assert evidence.json()[0]["verified_profit"] is False
        assert evidence.json()[0]["platform"] == "synthetic_test_fixture"
        assert evidence.json()[0]["ingestion_route"] == "user_submitted_unverified"

        backtest = client.post("/backtests/strategy", json={
            "strategy_family": "breakout",
            "market": "gold",
            "symbol": "XAUUSD",
            "timeframe": "1h",
            "direction": "both",
            "bars": make_bars(),
            "lookback": 20,
            "atr_period": 14,
            "stop_atr": 2.5,
            "reward_risk": 2.0,
            "fee_bps": 5.0,
            "slippage_bps": 2.0,
            "initial_equity": 10000,
            "risk_fraction": 0.005,
            "market_context": {},
            "fast_period": 10,
            "slow_period": 30,
            "rsi_period": 14,
            "oversold": 30,
            "overbought": 70,
            "momentum_period": 10,
            "momentum_threshold_pct": 0.25,
            "scalp_max_holding_bars": 5,
            "order_flow_imbalance_threshold": 0.25,
            "folds": 3,
        })
        assert backtest.status_code == 200
        result = backtest.json()
        assert result["metrics"]["strategy_family"] == "breakout"
        assert result["evaluation"]["status"] == "manual_review"
        assert result["metrics"]["market_data_validation"]["simulation_complete"] is False

        summary = client.get("/reports/summary").json()
        assert summary["sources"] == 1
        assert summary["strategies"] == 1
        assert summary["backtests"] == 1
