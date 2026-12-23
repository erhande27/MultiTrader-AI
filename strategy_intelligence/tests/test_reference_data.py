from app.reference_data import fetch_reference_rate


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


def test_reference_rate_is_explicitly_not_backtest_or_execution_data():
    client = Client({"base": "EUR", "quote": "USD", "date": "2026-12-23", "rate": 1.17})
    result = fetch_reference_rate("eur", "usd", "2026-12-23", client)
    assert result["rate"] == 1.17
    assert result["provider"] == "Frankfurter"
    assert result["backtest_eligible"] is False
    assert result["execution_cost_eligible"] is False
    assert client.calls[0][1] == {"date": "2026-12-23"}


def test_reference_rate_rejects_invalid_codes_and_dates():
    import pytest
    with pytest.raises(ValueError):
        fetch_reference_rate("EURO", "USD", client=Client({}))
    with pytest.raises(ValueError):
        fetch_reference_rate("EUR", "USD", "not-a-date", Client({}))


def test_same_currency_is_local_and_does_not_call_provider():
    result = fetch_reference_rate("USD", "USD")
    assert result["rate"] == 1.0
    assert result["backtest_eligible"] is False


def test_reference_rate_rejects_mismatched_provider_payload():
    import pytest
    client = Client({"base": "EUR", "quote": "GBP", "date": "2026-12-23", "rate": 0.86})
    with pytest.raises(ValueError):
        fetch_reference_rate("EUR", "USD", client=client)
