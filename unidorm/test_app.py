import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import app


def test_health_endpoint():
    client = app.test_client()
    response = client.get("/health")
    assert response.status_code == 200
    data = response.get_json()
    assert data["status"] == "healthy"


def test_login_page_loads():
    client = app.test_client()
    response = client.get("/login")
    assert response.status_code == 200
    assert "unidorm" in response.get_data(as_text=True).lower()


def test_vacancies_api():
    client = app.test_client()
    response = client.get("/api/vacancies")
    assert response.status_code == 200
    data = response.get_json()
    assert data["status"] == "ok"
    assert "available_rooms" in data
