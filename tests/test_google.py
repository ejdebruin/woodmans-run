"""Google OAuth flow with local discovery, signing keys and token exchange."""
import time
from urllib.parse import parse_qs, urlsplit

import pytest

from app import create_app


@pytest.fixture
def google(tmp_path, monkeypatch):
    pytest.importorskip("authlib")
    from joserfc import jwt
    from joserfc.jwk import RSAKey

    key = RSAKey.generate_key(2048, {"kid":"test"})
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "demo-client")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "local-test-only")
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", "http://localhost/auth/google/callback")
    monkeypatch.setenv("GOOGLE_ALLOWED_EMAILS", "cook@example.org,other@example.org")
    monkeypatch.setenv("AUTH_MODE", "google")
    monkeypatch.setenv("AUTO_CREATE_ACCOUNTS", "true")
    monkeypatch.setenv("ALLOW_LOCAL_LOGIN", "false")
    app = create_app(str(tmp_path))
    client = app.test_client()
    provider = app.extensions["authlib.integrations.flask_client"].google
    issuer = "https://accounts.google.com"
    metadata = dict(issuer=issuer, authorization_endpoint=issuer + "/o/oauth2/v2/auth",
                    id_token_signing_alg_values_supported=["RS256"],
                    jwks={"keys":[key.as_dict(private=False)]})
    monkeypatch.setattr(provider, "load_server_metadata", lambda:metadata)

    def login(**claims):
        start = client.get("/auth/google")
        query = parse_qs(urlsplit(start.location).query)
        assert query["code_challenge_method"] == ["S256"]
        assert query["redirect_uri"] == ["http://localhost/auth/google/callback"]
        now = int(time.time())
        payload = dict(sub="test-id", email="cook@example.org", email_verified=True,
                       iss=issuer, iat=now, exp=now+300, aud="demo-client", nonce=query["nonce"][0])
        payload.update(claims)
        signed = jwt.encode({"alg":"RS256", "kid":"test"}, payload, key)
        def exchange(**kwargs):
            assert kwargs["code_verifier"]
            return {"access_token":"fake", "id_token":signed}
        monkeypatch.setattr(provider, "fetch_access_token", exchange)
        return client.get("/auth/google/callback", query_string=dict(
            state=query["state"][0], code="example"))
    return client, login


def test_google_only_and_logout(google):
    client, login = google
    assert b'Sign in with Google' in client.get("/").data
    assert client.get("/api/profile").status_code == 401
    assert client.get("/auth/google/callback?state=wrong&code=example").status_code == 403
    assert login().status_code == 302
    profile = client.get("/api/profile").json
    assert profile["zip"] == "" and profile["user"] != "cook"
    assert client.post("/api/onboard", json=dict(user=profile["user"], zip="53704")).status_code == 200
    assert client.post("/api/account/signup", json={}).status_code == 403
    assert client.post("/api/account/logout", json={}).status_code == 200
    assert client.get("/api/profile").status_code == 401
    assert login(email="other@example.org").status_code == 302
    assert client.get("/api/profile").json == dict(profile, zip="53704")


def test_google_rejects_untrusted_claims(google):
    client, login = google
    for claims in (dict(email="outside@example.net"), dict(email_verified=False),
                   dict(aud="other"), dict(iss="https://example.com"), dict(nonce="wrong")):
        assert login(**claims).status_code == 403
        assert client.get("/api/profile").status_code == 401


def test_google_and_local_login_can_coexist(google, tmp_path, monkeypatch):
    monkeypatch.setenv("ALLOW_LOCAL_LOGIN", "true")
    client = create_app(str(tmp_path)).test_client()
    home = client.get("/").data
    assert b'Sign in with Google' in home and b'id="account-form"' in home
    assert client.post("/api/account/signup", json=dict(
        user="cook", password="test-only", zip="53704")).json["user"] == "cook"
