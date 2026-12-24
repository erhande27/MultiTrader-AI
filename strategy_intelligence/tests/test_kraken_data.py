import pytest
from app import kraken_data


class Response:
    def __init__(self, payload):
        self.payload = payload
    def raise_for_status(self):
        return None
    def json(self):
        return self.payload


class Client:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []
    def get(self, url, params):
        self.calls.append((url, params))
        return Response(self.payload)


def test_kraken_adapter_disabled_by_default(monkeypatch):
    monkeypatch.delenv("GTSI_KRAKEN_DATA_AUTHORIZED", raising=False)
    with pytest.raises(PermissionError):
        kraken_data.fetch_kraken_ohlc("BTC/USD", client=Client({}))


def test_kraken_adapter_normalizes_and_drops_forming_candle(monkeypatch):
    monkeypatch.setenv("GTSI_KRAKEN_DATA_AUTHORIZED", "true")
    client = Client({"error": [], "result": {
        "BTC/USD": [
            [1000, "10", "12", "9", "11", "10.5", "3", 4],
            [1060, "11", "13", "10", "12", "11.5", "2", 2],
            [1120, "12", "14", "11", "13", "12.5", "0", 0],
        ], "last": 1180
    }})
    result = kraken_data.fetch_kraken_ohlc("BTC/USD", 1, client=client)
    assert result["bar_count"] == 2
    assert result["forming_candle_removed"] is True
    assert result["bars"][0]["volume"] == 3.0
    assert result["bars"][0]["timestamp"].endswith("+00:00")
    assert result["market_type"] == "spot"
    assert result["venue"] == "Kraken"
    assert result["backtest_eligible"] is False
    assert result["execution_cost_eligible"] is False
    assert client.calls[0][1]["assetVersion"] == 1


def test_kraken_adapter_rejects_bad_pair_interval_and_timestamp(monkeypatch):
    monkeypatch.setenv("GTSI_KRAKEN_DATA_AUTHORIZED", "true")
    client = Client({"error": [], "result": {"BTC/USD": [], "last": 0}})
    with pytest.raises(ValueError):
        kraken_data.fetch_kraken_ohlc("https://evil.example")
    with pytest.raises(ValueError):
        kraken_data.fetch_kraken_ohlc("BTC/USD", 2)
    bad = Client({"error": [], "result": {
        "BTC/USD": [[1000, "10", "12", "9", "11", "10", "3", 4],
                    [1000, "10", "12", "9", "11", "10", "3", 4]], "last": 0
    }})
    with pytest.raises(RuntimeError):
        kraken_data.fetch_kraken_ohlc("BTC/USD", client=bad)


def test_kraken_adapter_rejects_provider_error(monkeypatch):
    monkeypatch.setenv("GTSI_KRAKEN_DATA_AUTHORIZED", "true")
    client = Client({"error": ["EGeneral:Invalid arguments"], "result": {}})
    with pytest.raises(RuntimeError):
        kraken_data.fetch_kraken_ohlc("BTC/USD", client=client)


def test_kraken_api_route_returns_403_without_authorization(monkeypatch):
    from fastapi import HTTPException
    from app import main
    def denied(*args):
        raise PermissionError("not authorized")
    monkeypatch.setattr(main, "fetch_kraken_ohlc", denied)
    with pytest.raises(HTTPException) as error:
        main.kraken_public_ohlc("BTC/USD", 60, None)
    assert error.value.status_code == 403


def test_kraken_api_route_maps_provider_failure_to_502(monkeypatch):
    from fastapi import HTTPException
    from app import main
    def failed(*args):
        raise RuntimeError("bad provider response")
    monkeypatch.setattr(main, "fetch_kraken_ohlc", failed)
    with pytest.raises(HTTPException) as error:
        main.kraken_public_ohlc("BTC/USD", 60, None)
    assert error.value.status_code == 502


def test_kraken_adapter_rejects_non_finite_prices(monkeypatch):
    monkeypatch.setenv("GTSI_KRAKEN_DATA_AUTHORIZED", "true")
    client = Client({"error": [], "result": {
        "BTC/USD": [[1000, "10", "nan", "9", "11", "10", "3", 4]], "last": 0
    }})
    with pytest.raises(RuntimeError):
        kraken_data.fetch_kraken_ohlc("BTC/USD", client=client)
