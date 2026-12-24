from app.provider_readiness import provider_readiness


def test_provider_readiness_does_not_leak_credentials_or_claim_global_coverage():
    report = provider_readiness({
        "GTSI_TIKTOK_DATA365_API_TOKEN": "secret-token-value",
        "GTSI_TIKTOK_MELTWATER_API_TOKEN": "meltwater-secret",
        "GTSI_TIKTOK_MELTWATER_SAVED_SEARCH_ID": "search-123",
    })
    assert report["global_coverage_claimed"] is False
    assert report["providers"][0]["credentials_configured"] is True
    assert report["providers"][0]["connector_implemented"] is False
    assert "secret-token-value" not in str(report)
    assert "meltwater-secret" not in str(report)


def test_research_api_is_not_assumed_available_for_commercial_workflow():
    report = provider_readiness({
        "GTSI_TIKTOK_RESEARCH_CLIENT_KEY": "key",
        "GTSI_TIKTOK_RESEARCH_CLIENT_SECRET": "secret",
    })
    research = next(p for p in report["providers"] if p["id"] == "tiktok_research_api")
    assert research["connector_implemented"] is False
    assert research["status"].startswith("not_eligible")
