from fastapi.testclient import TestClient

from backend.app.main import app


def test_html_and_es_modules_revalidate_after_deploy():
    client = TestClient(app)
    for path in ("/index.html", "/src/app.js", "/src/dashboard.js", "/src/events.js", "/src/dashboard.css", "/src/styles.css"):
        response = client.get(path)
        assert response.status_code == 200, path
        assert response.headers["cache-control"] == "no-cache, must-revalidate", path
        assert response.headers.get("etag"), path


def test_unrelated_assets_keep_default_cache_policy():
    response = TestClient(app).get("/vendor/lwc/NOTICE")
    assert response.status_code == 200
    assert response.headers.get("cache-control") != "no-cache, must-revalidate"
