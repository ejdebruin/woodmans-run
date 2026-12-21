"""Optional Cloudflare Access authentication for a dedicated tunnel origin."""
import json
from pathlib import Path
import re

from flask import abort, request
import jwt


class CloudflareAccess:
    def __init__(self, config_path):
        config = json.loads(Path(config_path).read_text(encoding="utf-8-sig"))
        team = config["team"]
        self.audience = config["audience"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", team):
            raise ValueError("Expected the Cloudflare Access team name.")
        if not re.fullmatch(r"[a-f0-9]{64}", self.audience):
            raise ValueError("Expected a Cloudflare Access application AUD tag.")
        self.issuer = f"https://{team}.cloudflareaccess.com"
        self.keys = jwt.PyJWKClient(f"{self.issuer}/cdn-cgi/access/certs", timeout=5)
        self.accounts = {}
        for email, username in config.get("accounts", {}).items():
            if not re.fullmatch(r"[a-z0-9_.-]{3,32}", username):
                raise ValueError("Expected a local username in the Access account mapping.")
            self.accounts[email.strip().lower()] = username
        if "" in self.accounts:
            raise ValueError("An account mapping needs an email address.")

    def identity(self):
        token = request.headers.get("Cf-Access-Jwt-Assertion")
        if not token:
            abort(403, "Sign in through Cloudflare Access.")
        try:
            key = self.keys.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token, key.key, algorithms=["RS256"], issuer=self.issuer,
                audience=self.audience, options={"require": ["exp", "iat", "sub", "email"]},
            )
        except jwt.PyJWKClientConnectionError:
            abort(503, "Could not reach Cloudflare Access. Please retry.")
        except (jwt.PyJWTError, ValueError, TypeError):
            abort(403, "Invalid or expired Cloudflare Access sign-in.")
        email = claims["email"]
        if (claims.get("type") != "app" or not isinstance(email, str)
                or not email.strip() or not claims.get("sub")):
            abort(403)
        return self.issuer, claims["sub"], email.strip().lower()
