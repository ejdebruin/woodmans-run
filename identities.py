"""Resolve verified identities without guessing ownership from an email prefix."""
import json
import os
import re
import secrets
from urllib.parse import urlsplit

from flask import abort, redirect, request, session


def flag(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    if value.lower() not in ("1", "true", "0", "false"):
        raise ValueError(f"{name} must be true or false.")
    return value.lower() in ("1", "true")


def resolve_user(db, identity, accounts, auto_create):
    issuer, subject, email = identity
    # An operator may explicitly link an existing local account. Never create a
    # configured target if the operator mistyped its username.
    if email in accounts:
        target = accounts[email]
        if db.execute("SELECT 1 FROM users WHERE username=?", (target,)).fetchone():
            return target
        abort(403, "The linked account does not exist.")

    def existing():
        return db.execute(
            "SELECT username FROM identities WHERE issuer=? AND subject=?",
            (issuer, subject)).fetchone()

    row = existing()
    if row:
        return row[0]
    if not auto_create:
        abort(403, "No account is linked to this sign-in.")
    # Concurrent requests from one new browser must create exactly one account.
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = existing()
        if row:
            return row[0]
        prefix = re.sub("[^a-z0-9]", "", email.split("@")[0])[:12] or "shopper"
        while True:
            username = f"{prefix}-{secrets.token_hex(3)}"
            # An empty password field explicitly disables password sign-in.
            if db.execute("INSERT OR IGNORE INTO users VALUES (?, '', '')", (username,)).rowcount:
                break
        db.execute("INSERT INTO identities VALUES (?, ?, ?)", (issuer, subject, username))
        return username


def configure_google(app, resolve):
    """Register the optional authorization-code flow with a fixed redirect URI."""
    from authlib.integrations.flask_client import OAuth
    from authlib.common.errors import AuthlibBaseError
    from joserfc.errors import JoseError
    from requests import RequestException

    callback = os.environ["GOOGLE_REDIRECT_URI"]
    url = urlsplit(callback)
    if (not url.hostname or url.path != "/auth/google/callback" or url.query or url.fragment
            or url.username or url.password or not (
                url.scheme == "https" or
                (url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1", "::1"}))):
        raise ValueError("Use an HTTPS Google callback or HTTP on localhost.")
    if url.scheme == "https":
        app.config["SESSION_COOKIE_SECURE"] = True
    client_id = os.environ["GOOGLE_CLIENT_ID"]
    secret = os.environ["GOOGLE_CLIENT_SECRET"]
    if not client_id or not secret:
        raise ValueError("Google client credentials are required.")
    google = OAuth(app).register(
        "google", client_id=client_id, client_secret=secret,
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email", "code_challenge_method": "S256", "timeout": 10},
    )
    allowed = {email.strip().lower() for email in os.getenv("GOOGLE_ALLOWED_EMAILS", "").split(",")
               if email.strip()}
    accounts = {email.strip().lower(): name for email, name in
                json.loads(os.getenv("GOOGLE_ACCOUNTS", "{}")).items()}

    def current_user():
        data = session.get("google")
        if not data:
            return None
        if data["client"] != client_id or (allowed and data["email"] not in allowed):
            session.clear()
            abort(403, "This Google account is not approved.")
        return resolve(("https://accounts.google.com", data["sub"], data["email"]), accounts)

    @app.get("/auth/google")
    def google_login():
        if request.host.lower() != url.netloc.lower():
            abort(400, "Open the site at its configured Google sign-in address.")
        try:
            return google.authorize_redirect(callback)
        except (RequestException, AuthlibBaseError):
            abort(503, "Google sign-in is unavailable. Try again.")

    @app.get("/auth/google/callback")
    def google_callback():
        if request.host.lower() != url.netloc.lower():
            abort(400)
        try:
            # Authlib verifies state, issuer, signature, audience, expiry and nonce.
            token = google.authorize_access_token()
        except (AuthlibBaseError, JoseError, RequestException, ValueError, KeyError):
            abort(403, "Google sign-in failed. Return to the app and try again.")
        info = token.get("userinfo") or {}
        email = info.get("email")
        if (not token.get("id_token") or not isinstance(email, str) or not email.strip()
                or info.get("email_verified") is not True or not info.get("sub")):
            abort(403, "A verified Google account is required.")
        session.clear()
        session["google"] = dict(client=client_id, sub=info["sub"], email=email.strip().lower())
        try:
            current_user()
        except Exception:
            session.clear()
            raise
        session.permanent = True
        return redirect("/")

    return current_user
