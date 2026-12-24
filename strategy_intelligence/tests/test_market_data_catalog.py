from app.market_data_catalog import market_data_catalog


def test_catalog_does_not_claim_any_market_simulation_complete():
    result = market_data_catalog()
    assert result["global_simulation_complete"] is False
    assert set(result["market_status"]) == {"gold", "forex", "crypto", "equities", "futures"}
    for source in result["api_key_free_sources"]:
        assert source["backtest_eligible"] is False
        assert source["execution_cost_eligible"] is False


def test_catalog_marks_crypto_as_partial_and_other_markets_unsupported_or_reference_only():
    result = market_data_catalog()["market_status"]
    assert result["crypto"]["status"] == "partial_spot_only_not_backtest_eligible"
    assert result["crypto"]["supported_market_types"] == ["spot"]
    assert result["crypto"]["unsupported_market_types"] == ["perpetual", "dated_future"]
    assert result["forex"]["status"] == "reference_rates_only"
    assert result["gold"]["status"] == "manual_review_source_rights_and_provider_lineage"
    assert result["gold"]["backtest_eligible"] is False
    assert result["equities"]["ohlcv_source"] is None
    assert result["equities"]["corporate_action_source"] is None
    assert result["equities"]["delisted_universe_source"] is None
    assert result["futures"]["ohlcv_source"] is None


def test_local_gold_archive_provenance_is_explicit_and_not_backtest_eligible():
    archive = market_data_catalog()["known_local_archives"][0]
    assert archive["instrument"] == "XAUUSD"
    assert archive["timeframe"] == "H4"
    assert archive["bars"] == 391
    assert archive["source_breakdown"] == {
        "Dukascopy bid/ask midpoint": 193,
        "BiQuote": 198,
    }
    assert archive["authorization_status"] == "manual_review_required"
    assert archive["backtest_eligible"] is False
    assert archive["execution_cost_eligible"] is False


def test_catalog_api_route_is_exposed():
    from app import main
    result = main.market_data_coverage_catalog()
    assert result["global_simulation_complete"] is False
    assert result["market_status"]["gold"]["backtest_eligible"] is False



def test_fx_broker_candidates_are_not_misrepresented_as_integrated_feeds():
    candidates = market_data_catalog()["candidate_sources"]
    assert {item["provider"] for item in candidates} == {"BiQuote", "OANDA v20"}
    assert all(item["integrated"] is False for item in candidates)
    assert all(item["backtest_eligible"] is False for item in candidates)
    assert all(item["execution_cost_eligible"] is False for item in candidates)
