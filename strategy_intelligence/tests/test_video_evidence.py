from app.video_evidence import assess_video_text

def test_detects_trade_profit_claim_without_treating_it_as_verified():
    result = assess_video_text(
        "XAUUSD gold trading: made $450 profit today, 3% gain. RSI 14, 1h breakout, "
        "buy above resistance, stop loss below support."
    )
    assert result["content_type"] == "profit_claim_video"
    assert result["claimed_outcome"] == "profit"
    assert result["profit_claim_detected"] is True
    assert result["verified_profit"] is False
    assert result["requires_independent_verification"] is True
    assert result["numeric_claims_unverified"]

def test_flags_promotional_claims_separately_from_profit_evidence():
    result = assess_video_text(
        "Forex trading profit $200. Join my VIP signals group for guaranteed profit."
    )
    assert result["content_type"] == "profit_claim_video"
    assert result["promotion_flags"]
    assert result["verified_profit"] is False

def test_ignores_unrelated_profit_language():
    result = assess_video_text("My small business made a profit this quarter.")
    assert result["content_type"] == "not_trade_related"
    assert result["profit_claim_detected"] is True
