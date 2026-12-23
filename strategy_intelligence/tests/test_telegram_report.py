from app.telegram_report import build_report_text

def test_report_is_research_only_and_contains_top_candidates():
    summary = {"sources": 4, "strategies": 3, "backtests": 2}
    ranking = {"items": [{
        "rank": 1, "market": "gold", "symbol": "XAUUSD", "timeframe": "4h",
        "status": "promising_candidate_requires_forward_test",
        "out_of_sample": {"profit_factor": 1.25, "closed_trades": 18},
    }]}
    text = build_report_text(summary, ranking)
    assert "Kaynak: 4" in text
    assert "XAUUSD" in text
    assert "yatırım tavsiyesi değildir" in text

def test_scheduler_requires_explicit_opt_in_and_credentials():
    from app.scheduler import scheduler_configured
    assert scheduler_configured({}) is False
    assert scheduler_configured({"GTSI_TELEGRAM_ENABLED": "true"}) is False
    assert scheduler_configured({
        "GTSI_TELEGRAM_ENABLED": "true",
        "GTSI_TELEGRAM_BOT_TOKEN": "token",
        "GTSI_TELEGRAM_CHAT_ID": "chat",
    }) is True


def test_telegram_sender_does_not_send_without_opt_in(monkeypatch):
    from app.telegram_report import send_telegram_report
    monkeypatch.setenv("GTSI_TELEGRAM_ENABLED", "false")
    assert send_telegram_report() == {"sent": False, "reason": "telegram_reporting_disabled"}

def test_telegram_sender_requires_both_credentials(monkeypatch):
    from app.telegram_report import send_telegram_report
    monkeypatch.setenv("GTSI_TELEGRAM_ENABLED", "true")
    monkeypatch.delenv("GTSI_TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("GTSI_TELEGRAM_CHAT_ID", raising=False)
    assert send_telegram_report() == {"sent": False, "reason": "telegram_credentials_missing"}


def test_telegram_sender_posts_only_after_explicit_opt_in(monkeypatch):
    import app.telegram_report as reporter
    monkeypatch.setenv("GTSI_TELEGRAM_ENABLED", "true")
    monkeypatch.setenv("GTSI_TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setenv("GTSI_TELEGRAM_CHAT_ID", "test-chat")
    monkeypatch.setattr(reporter, "load_report_data", lambda: (
        {"sources": 1, "strategies": 1, "backtests": 1}, {"items": []}
    ))
    calls = {}
    class Response:
        def raise_for_status(self):
            return None
        def json(self):
            return {"ok": True, "result": {"message_id": 123}}
    def fake_post(url, json, timeout):
        calls.update({"url": url, "json": json, "timeout": timeout})
        return Response()
    monkeypatch.setattr(reporter.httpx, "post", fake_post)
    result = reporter.send_telegram_report()
    assert result == {"sent": True, "message_id": 123}
    assert calls["json"]["chat_id"] == "test-chat"
    assert "yatırım tavsiyesi değildir" in calls["json"]["text"]


def test_scheduler_can_be_enabled_for_youtube_without_telegram():
    from app.scheduler import scheduler_configured
    assert scheduler_configured({
        "GTSI_YOUTUBE_COLLECTION_ENABLED": "true",
        "GTSI_YOUTUBE_API_KEY": "youtube-key",
    }) is True
