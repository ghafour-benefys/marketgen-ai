"""Contrat de la passerelle locale. Aucun appel réseau ou accès à PostgreSQL."""

from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient

from app.social_proxy import create_app

IMAGE = "/api/v1/public/images/eyJabc._payload-1.sig_2.jpg"
JPEG = b"\xff\xd8\xff\xe0test\xff\xd9"


def _client(handler):
    return TestClient(create_app(transport=httpx.MockTransport(handler)), follow_redirects=False)


@pytest.fixture
def client():
    def unexpected(request):
        pytest.fail("Cette route ne doit pas joindre l’API.")

    with _client(unexpected) as test_client:
        yield test_client


def test_only_intended_public_routes(client):
    assert client.get("/health").json() == {"service": "marketgen-social", "status": "ok"}
    for path in (
        "/",
        "/docs",
        "/redoc",
        "/openapi.json",
        "/api/v1/brands",
        "/Reseaux/",
        "/api/v1/public/images/plain.jpg",
        "/api/v1/public/images/a.b.c.png",
        "/api/v1/public/images/a.b.c%2Fd.jpg",
    ):
        assert client.get(path).status_code == 404
    assert client.post("/api/v1/social/callback").status_code == 404
    assert client.post(IMAGE).status_code == 405


def test_callback_preserves_only_encoded_oauth_fields_on_fixed_local_origin(client):
    fields = {"code": "c+bar#_&other=x", "state": "a.b.c"}
    response = client.get(
        "/Reseaux",
        params={**fields, "redirect_uri": "https://example.test", "next": "extra"},
        headers={"Host": "example.test"},
    )
    assert response.status_code == 303
    dest = urlsplit(response.headers["location"])
    assert (dest.scheme, dest.netloc, dest.path) == ("http", "localhost:8501", "/Reseaux")
    assert parse_qs(dest.query) == {key: [value] for key, value in fields.items()}
    assert not dest.fragment
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["referrer-policy"] == "no-referrer"


def test_callback_denial_drops_provider_details_and_rejects_incomplete_returns(client):
    denial = client.get("/Reseaux?error=refused&error_description=private&state=x&code=y")
    assert denial.status_code == 303
    assert denial.headers["location"] == "http://localhost:8501/Reseaux?error=access_denied"
    for query in ("code=private", "state=x", "code=1&code=2&state=x", "code=&state=x"):
        response = client.get(f"/Reseaux?{query}")
        assert response.status_code == 400 and not response.content


@pytest.mark.parametrize("method", ["GET", "HEAD"])
def test_only_jpeg_bytes_relayed_with_no_credentials_or_client_routing(method, monkeypatch):
    monkeypatch.setenv("SOCIAL_INTERNAL_API_URL", "http://api:8000/")

    def serve(request):
        assert request.method == "GET" and str(request.url) == f"http://api:8000{IMAGE}"
        assert not {"authorization", "cookie", "x-forwarded-host"}.intersection(request.headers)
        return httpx.Response(
            200, content=JPEG, headers={"Content-Type": "image/jpeg", "Set-Cookie": "a=b"}
        )

    with _client(serve) as client:
        response = client.request(
            method,
            IMAGE + "?extra=ignored",
            headers={"Cookie": "secret=value", "Authorization": "Bearer token"},
        )
    assert response.status_code == 200
    assert response.content == (JPEG if method == "GET" else b"")
    assert response.headers["content-type"] == "image/jpeg"
    assert int(response.headers["content-length"]) == len(JPEG)
    assert "set-cookie" not in response.headers
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    ("status", "media_type", "expected"),
    [(200, "text/html", 502), (200, "image/jpeg", 502), (302, "", 502), (400, "", 404)],
)
def test_does_not_relay_redirects_non_jpeg_or_internal_errors(
    status, media_type, expected, monkeypatch
):
    monkeypatch.delenv("SOCIAL_INTERNAL_API_URL", raising=False)

    def upstream(request):
        assert str(request.url) == f"http://127.0.0.1:8000{IMAGE}"
        return httpx.Response(
            status,
            headers={"Location": "https://example.test/", "Content-Type": media_type},
            content=b"private",
        )

    with _client(upstream) as client:
        response = client.get(IMAGE)
    assert response.status_code == expected
    assert not response.content and "location" not in response.headers


@pytest.mark.parametrize(("error", "status"), [(httpx.ConnectError, 502), (httpx.ReadTimeout, 504)])
def test_network_failure_is_sanitized(error, status):
    def offline(request):
        raise error("private connection details")

    with _client(offline) as client:
        response = client.get(IMAGE)
    assert response.status_code == status and not response.content
