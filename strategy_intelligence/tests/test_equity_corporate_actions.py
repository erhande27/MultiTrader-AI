import pytest

from app.equity_corporate_actions import (
    normalize_equity_corporate_actions,
    validate_equity_corporate_action_context,
    validate_equity_dividend_context,
)

AUTH = {"status": "approved", "authorization_reference": "written-provider-permission"}


def base_context():
    return {
        "corporate_action_provider": "TestData",
        "corporate_action_authorization": AUTH,
        "corporate_action_coverage_complete": True,
        "delisted_universe_covered": True,
        "delisted_universe_reference": "point-in-time-universe-2026",
        "universe_as_of": "2026-12-23",
        "adjusted_for_splits": True,
        "split_adjustment_method": "event_adjusted",
        "split_adjustment_reference": "adjustment-pipeline-v1",
        "symbol": "ABC",
        "quote_currency": "USD",
        "dividend_policy": "adjusted_total_return",
        "corporate_action_events": [{
            "event_type": "split", "effective_date": "2026-06-01",
            "symbol": "ABC", "split_ratio": 2.0, "source": "TestData",
        }],
        "dividend_events": [],
    }


def test_corporate_actions_require_authorization_and_delisted_coverage():
    context = base_context()
    assert validate_equity_corporate_action_context(context) is True
    context["corporate_action_authorization"] = {}
    assert validate_equity_corporate_action_context(context) is False
    context = base_context()
    context["delisted_universe_covered"] = False
    assert validate_equity_corporate_action_context(context) is False


def test_split_event_requires_positive_ratio_and_chronological_date():
    context = base_context()
    context["corporate_action_events"][0]["split_ratio"] = 0
    assert validate_equity_corporate_action_context(context) is False
    context = base_context()
    context["corporate_action_events"].append({
        "event_type": "cash_dividend", "effective_date": "2026-05-01",
        "symbol": "ABC", "amount_per_share": 0.2, "currency": "USD", "source": "TestData",
    })
    assert validate_equity_corporate_action_context(context) is False


def test_merger_spinoff_symbol_change_and_delisting_need_explicit_outcomes():
    context = base_context()
    context["corporate_action_events"] = [
        {"event_type": "merger", "effective_date": "2026-05-01", "symbol": "ABC",
         "successor_symbol": "XYZ", "stock_exchange_ratio": 0.5, "source": "TestData"},
        {"event_type": "spinoff", "effective_date": "2026-06-01", "symbol": "ABC",
         "child_symbol": "CHD", "distribution_ratio": 0.25, "source": "TestData"},
        {"event_type": "symbol_change", "effective_date": "2026-07-01", "symbol": "ABC",
         "new_symbol": "NEW", "source": "TestData"},
        {"event_type": "delisting", "effective_date": "2026-08-01", "symbol": "ABC",
         "delisting_outcome": "worthless", "cash_consideration_per_share": 0, "source": "TestData"},
    ]
    assert validate_equity_corporate_action_context(context) is True
    context["corporate_action_events"][-1]["delisting_outcome"] = "unknown"
    assert validate_equity_corporate_action_context(context) is False


def test_cash_dividends_require_source_currency_and_authorization():
    context = base_context()
    context["dividend_policy"] = "cashflow"
    context["corporate_action_events"].append({
        "event_type": "cash_dividend", "effective_date": "2026-07-01",
        "symbol": "ABC", "amount_per_share": 0.5, "currency": "USD", "source": "TestData",
    })
    context["dividend_events"] = [{
        "ex_date": "2026-07-01", "symbol": "ABC", "amount_per_share": 0.5,
        "currency": "USD", "source": "TestData",
    }]
    assert validate_equity_dividend_context(context) is True
    assert validate_equity_corporate_action_context(context) is True
    context["dividend_events"][0]["currency"] = "EUR"
    assert validate_equity_corporate_action_context(context) is False


def test_normalizer_does_not_claim_adjusted_backtest_eligibility():
    context = normalize_equity_corporate_actions(
        [{"event_type": "cash_dividend", "effective_date": "2026-07-01",
          "symbol": "ABC", "amount_per_share": 0.5, "currency": "USD", "source": "TestData"}],
        "TestData", "ABC", AUTH, True, True, "provider_adjusted", "vendor-adjustment-v3",
        "USD", "cashflow",
        delisted_universe_reference="point-in-time-universe-2026",
        universe_as_of="2026-12-23",
    )
    assert context["dividend_events"][0]["amount_per_share"] == 0.5
    assert context["backtest_eligible"] is False
