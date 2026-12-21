"""Exercise the optional tunnel mode with isolated accounts and a local test issuer."""
import json
import time

import pytest

from app import create_app


@pytest.fixture
def linked(tmp_path, monkeypatch):
    jwt = pytest.importorskip("jwt")
    rsa = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.rsa")
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    key = jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key(), as_dict=True)
    key.update(kid="example", alg="RS256", use="sig")
    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", lambda self: {"keys": [key]})
    path = tmp_path / "access.json"
    path.write_text(json.dumps(dict(team="example", audience="a" * 64,
                                    accounts={"cook@example.com": "cook",
                                              "other@example.com": "other",
                                              "missing@example.com": "missing"})))
    local = create_app(str(tmp_path)).test_client()
    for user in ("other", "cook"):
        assert local.post("/api/account/signup", json=dict(
            user=user, password="test-local", zip="53704")).status_code == 200
    remote = create_app(str(tmp_path), access_config=path).test_client()

    def headers(**overrides):
        now = int(time.time())
        claims = dict(iss="https://example.cloudflareaccess.com", aud=["a" * 64],
                      type="app", sub="test", email="cook@example.com",
                      iat=now, exp=now + 300)
        claims.update(overrides)
        token = jwt.encode(claims, private, algorithm="RS256", headers={"kid": "example"})
        return {"Cf-Access-Jwt-Assertion": token}

    return local, remote, headers


def test_linked_profile_and_lists(linked):
    local, remote, headers = linked
    auth = headers(email="Cook@EXAMPLE.COM")
    home = remote.get("/", headers=auth)
    assert home.status_code == 200 and b"data-access" in home.data
    assert b"<span>cook</span>" in home.data and b'id="account-form"' not in home.data
    assert "no-store" in home.headers["Cache-Control"]
    assert "Set-Cookie" not in home.headers
    assert remote.get("/api/profile", headers=auth).json == local.get("/api/profile").json
    doc = {"id": "b" * 24, "items": [{"raw": "rice"}], "zip": "53704"}
    assert remote.post("/api/lists/" + doc["id"], headers=auth,
                       json={"user": "cook", "list": doc}).status_code == 200
    assert local.get("/api/profile").json["lists"] == [doc]
    assert remote.post("/api/settings", headers=auth, json={
        "user": "cook", "mergeIngredients": False}).status_code == 200
    assert local.get("/api/settings").json == {"mergeIngredients": False}
    other = headers(email="other@example.com")
    assert remote.get("/api/profile", headers=other).json["lists"] == []
    assert remote.post("/api/lists/" + doc["id"], headers=other,
                       json={"user": "cook", "list": None}).status_code == 401
    assert remote.get("/api/profile").status_code == 403
    for action in ("login", "logout", "signup"):
        assert remote.post("/api/account/" + action, headers=auth, json={}).status_code == 403


def test_access_rejects_unverified_identity_and_stale_session(linked):
    local, remote, headers = linked
    remote.set_cookie("session", local.get_cookie("session").value)
    for invalid in [
        {}, {"Cf-Access-Authenticated-User-Email": "cook@example.com"},
        {"Cf-Access-Jwt-Assertion": "unreadable"}, headers(aud=["b" * 64]),
        headers(iss="https://wrong.cloudflareaccess.com"), headers(type="org"),
        headers(exp=int(time.time()) - 1), headers(email="unlinked@example.com"),
        headers(email="missing@example.com"), headers(email=None),
    ]:
        assert remote.get("/api/profile", headers=invalid).status_code == 403
    assert remote.get("/api/profile", headers=headers(email="other@example.com")).json["user"] == "other"


def test_local_mode_ignores_cloudflare_headers(tmp_path):
    local = create_app(str(tmp_path)).test_client()
    headers = {"Cf-Access-Authenticated-User-Email": "cook@example.com",
               "Cf-Access-Jwt-Assertion": "ignored"}
    assert local.get("/api/profile", headers=headers).json == {"user": None}
    assert b'id="account-form"' in local.get("/", headers=headers).data


def test_first_access_creates_private_account_and_requires_zip(linked, tmp_path):
    local, _, headers = linked
    config = tmp_path / "access.json"
    remote = create_app(str(tmp_path), access_config=config, auto_create=True).test_client()
    auth = headers(email="cook@another.example", sub="new")
    account = remote.get("/api/profile", headers=auth).json
    user = account["user"]
    assert user != "cook" and account == dict(user=user, zip="", lists=[])
    assert remote.post("/api/build", json={"recipe":"milk"}, headers=auth).status_code == 409
    for name, zipcode, status in [("cook", "53704", 401), (user, "bad", 400), (user, "01234", 200)]:
        assert remote.post("/api/onboard", json=dict(user=name, zip=zipcode),
                           headers=auth).status_code == status
    assert local.post("/api/account/login", json=dict(user=user, password="test-local")).status_code == 401
    assert remote.get("/api/profile", headers=headers()).json["user"] == "cook"
    # The stable provider ID survives an email change and disabled provisioning.
    reopened = create_app(str(tmp_path), access_config=config, auto_create=False).test_client()
    assert reopened.get("/api/profile", headers=headers(email="new@example.com", sub="new")).json == {
        "user": user, "zip": "01234", "lists": []}
    assert reopened.get("/api/profile", headers=headers(email="cook@another.example", sub="new2")).status_code == 403
    assert remote.get("/api/profile", headers=headers(email="missing@example.com")).status_code == 403
