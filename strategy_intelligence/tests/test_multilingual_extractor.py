from app.extractor import extract

def test_turkish_gold_strategy_clues():
    result = extract("ALTIN 4 saat grafikte alış için direnç kırılımı. RSI kullan, ATR tabanlı stop ve kâr al.")
    assert result["market"] == "gold"
    assert result["timeframe"] == "4h"
    assert result["direction"] == "long"
    assert "RSI" in result["indicators"]
    assert "breakout" in result["entry_clues"]
    assert "atr_stop" in result["exit_clues"]
    assert result["semantic_verification_required"] is True

def test_spanish_crypto_strategy_clues():
    result = extract("Bitcoin 1 hora: comprar ruptura con MACD y stop de pérdida, objetivo de beneficio.")
    assert result["market"] == "crypto"
    assert result["timeframe"] == "1h"
    assert result["direction"] == "long"
    assert "breakout" in result["entry_clues"]
    assert "stop_loss" in result["exit_clues"]

def test_french_equity_terms_and_no_substring_false_positive():
    result = extract("Actions NASDAQ en 1d, cassure de résistance avec VWAP.")
    assert result["market"] == "equities"
    assert result["timeframe"] == "1d"
    assert "breakout" in result["entry_clues"]
    assert extract("entries are managed with RSI")["market"] == "unknown"

def test_conflicting_directions_are_reported_as_both():
    assert extract("XAUUSD buy then sell")["direction"] == "both"
