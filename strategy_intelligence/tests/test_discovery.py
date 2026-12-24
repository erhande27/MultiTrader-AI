from app.discovery import build_query_catalog

def test_catalog_covers_five_markets_and_multiple_languages():
    result = build_query_catalog()
    assert set(result["markets"]) == {"gold", "forex", "crypto", "equities", "futures"}
    assert len(result["markets"]["gold"]["languages"]) >= 8
    assert result["collection_policy"] == "authorized_public_sources_only"
    for market in result["markets"].values():
        assert len(market["profit_video_queries"]) >= 5
        assert "profit" in market["target_content"]

def test_catalog_rejects_unknown_market():
    try:
        build_query_catalog(["memecoins"])
    except ValueError as exc:
        assert "Unsupported" in str(exc)
    else:
        raise AssertionError("unknown market must be rejected")
