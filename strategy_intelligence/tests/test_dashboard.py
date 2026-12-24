from fastapi.testclient import TestClient
from app.main import app

def test_dashboard_is_served():
    response = TestClient(app).get("/dashboard")
    assert response.status_code == 200
    assert "Global Trade Strategy Intelligence" in response.text
    assert "Kaynak / yayın dökümü ekle" in response.text
    assert "TikTok global veri kaynağı" in response.text
