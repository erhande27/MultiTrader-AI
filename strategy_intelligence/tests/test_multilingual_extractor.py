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


def test_strategy_family_classification_marks_supported_prototypes():
    trend = extract("EURUSD 1h trend following strategy using EMA and MACD.")
    mean_reversion = extract("Bitcoin mean reversion with RSI.")
    assert "trend_following" in trend["strategy_families"]
    assert trend["backtest_support"] == "prototype_available"
    assert "mean_reversion" in mean_reversion["strategy_families"]
    assert mean_reversion["backtest_support"] == "prototype_available"

def test_breakout_family_is_explicitly_supported_by_prototype():
    result = extract("XAUUSD 4h breakout using ATR stop loss.")
    assert "breakout" in result["strategy_families"]
    assert result["backtest_support"] == "prototype_available"


def test_momentum_family_is_marked_as_supported_prototype():
    result = extract("BTCUSD 1h momentum strategy using rate of change.")
    assert "momentum" in result["strategy_families"]
    assert result["backtest_support"] == "prototype_available"


def test_scalping_family_is_marked_as_prototype_supported():
    result = extract("XAUUSD 5m scalping strategy with EMA and ATR stop.")
    assert "scalping" in result["strategy_families"]
    assert result["backtest_support"] == "prototype_available"


def test_arabic_gold_and_breakout_terms_are_detected():
    result = extract("ذهب اختراق XAUUSD شراء")
    assert result["market"] == "gold"
    assert "breakout" in result["strategy_families"]
    assert result["direction"] == "long"

def test_chinese_equity_and_mean_reversion_terms_are_detected():
    result = extract("股票 均值回归 买入")
    assert result["market"] == "equities"
    assert "mean_reversion" in result["strategy_families"]

def test_japanese_futures_trend_terms_are_detected():
    result = extract("先物 トレンドフォロー")
    assert result["market"] == "futures"
    assert "trend_following" in result["strategy_families"]

def test_korean_crypto_scalping_terms_are_detected():
    result = extract("암호화폐 스캘핑")
    assert result["market"] == "crypto"
    assert "scalping" in result["strategy_families"]
