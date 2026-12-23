"""Transparent coverage catalogue for currently integrated no-key market data sources."""

def market_data_catalog() -> dict:
    return {
        "mode": "research_only",
        "api_key_free_sources": [
            {
                "provider": "Frankfurter",
                "data_type": "central_bank_reference_rates",
                "markets": ["forex"],
                "coverage": "219 currencies and 39 other assets from 133 central banks/official sources, subject to pair/provider/date availability",
                "api_key_required": False,
                "authorization_status": "provider terms apply; no blanket commercial-use licence is assumed",
                "backtest_eligible": False,
                "execution_cost_eligible": False,
            },
            {
                "provider": "Kraken Spot public OHLC",
                "data_type": "spot_ohlcv",
                "markets": ["crypto"],
                "coverage": "Kraken-listed spot pairs only; maximum 720 committed candles per REST OHLC query",
                "api_key_required": False,
                "authorization_status": "disabled_until_operator_confirms_applicable_permission",
                "backtest_eligible": False,
                "execution_cost_eligible": False,
            },
        ],
        "market_status": {
            "gold": {"ohlcv_source": None, "historical_execution_cost_source": None, "status": "unsupported_in_current_no_key_connectors"},
            "forex": {"ohlcv_source": None, "historical_execution_cost_source": None, "reference_rate_source": "Frankfurter", "status": "reference_rates_only"},
            "crypto": {"ohlcv_source": "Kraken Spot public OHLC (opt-in, capped history)", "historical_execution_cost_source": None, "status": "partial_spot_only_not_backtest_eligible"},
            "equities": {"ohlcv_source": None, "historical_execution_cost_source": None, "status": "unsupported_in_current_no_key_connectors"},
            "futures": {"ohlcv_source": None, "historical_execution_cost_source": None, "status": "unsupported_in_current_no_key_connectors"},
        },
        "global_simulation_complete": False,
        "note": "No currently integrated no-key source supplies complete, licensed, venue-specific historical OHLCV plus execution costs and market lifecycle data for any market family.",
    }
