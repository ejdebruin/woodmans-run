"""A small, self-hosted Woodman's list planner."""
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
from threading import BoundedSemaphore

from flask import Flask, Response, abort, g, jsonify, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from ingredients import cleaned_line, parse_recipe, rank
from identities import configure_google, flag, resolve_user
from sharing import install_sharing, valid_items, visible_lists
from offline import photos
from pricing import purchase_need
from recipes import RecipeServiceError, ingredient_names, recipes_by_name
from woodmans import LookupProblem, lookup, search_url

slots = BoundedSemaphore(2)
ZIP = re.compile(r"[0-9]{5}")


def database():
    if "db" not in g:
        g.db = sqlite3.connect(Path(g.root) / "lists.sqlite3")
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db


def create_app(instance=None, *, access_config=None, auth_mode=None, auto_create=None):
    app = Flask(__name__, instance_path=instance)
    root = Path(app.instance_path)
    root.mkdir(exist_ok=True, parents=True)
    key = root / "session.key"
    if not key.exists():
        key.write_bytes(secrets.token_bytes(32))
    app.config.update(SECRET_KEY=key.read_bytes(), MAX_CONTENT_LENGTH=512 * 1024,
                      SESSION_COOKIE_SAMESITE="Lax",
                      SESSION_COOKIE_SECURE=os.getenv("HTTPS_ONLY") == "1")
    mode = auth_mode or ("cloudflare" if access_config is not None else os.getenv("AUTH_MODE", "local"))
    if mode not in {"local", "google", "cloudflare"}:
        raise ValueError("AUTH_MODE must be local, google or cloudflare.")
    if auto_create is None:
        auto_create = flag("AUTO_CREATE_ACCOUNTS")
    local = mode == "local" or (mode == "google" and flag("ALLOW_LOCAL_LOGIN"))
    access = google = None

    def resolve(identity, accounts):
        return resolve_user(database(), identity, accounts, auto_create)

    if mode == "cloudflare":
        from cloudflare_access import CloudflareAccess
        access = CloudflareAccess(access_config or os.environ["CLOUDFLARE_ACCESS_CONFIG"])
    elif mode == "google":
        google = configure_google(app, resolve)

    @app.before_request
    def prepare():
        g.root = root
        if request.method == "POST":
            if not request.is_json or request.headers.get("Sec-Fetch-Site") == "cross-site":
                abort(403)
            if not isinstance(request.json, dict):
                abort(400)
        g.user = None
        if request.endpoint == "static":
            if access:
                access.identity()
            return
        if access:
            g.user = resolve(access.identity(), access.accounts)
        elif google and "google" in session:
            g.user = google()
        elif local:
            g.user = session.get("user")
        if not local and not g.user and request.path.startswith("/api/"):
            abort(401)
        if g.user and request.path.startswith("/api/") and request.endpoint not in (
                "profile", "onboard", "account", "ingredients"):
            row = database().execute("SELECT zip FROM users WHERE username=?", (g.user,)).fetchone()
            if not row or not row[0]:
                return jsonify(error="Enter your store ZIP before shopping."), 409

    @app.teardown_appcontext
    def close_db(_):
        if db := g.pop("db", None):
            db.close()

    with app.app_context():
        g.root = root
        database().executescript("""
            CREATE TABLE IF NOT EXISTS users (
                username TEXT PRIMARY KEY, password TEXT NOT NULL, zip TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS identities (
                issuer TEXT NOT NULL, subject TEXT NOT NULL,
                username TEXT NOT NULL REFERENCES users(username),
                PRIMARY KEY (issuer, subject)
            );
            CREATE TABLE IF NOT EXISTS user_settings (
                username TEXT PRIMARY KEY REFERENCES users(username),
                merge_ingredients INTEGER NOT NULL DEFAULT 1,
                show_prices INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS lists (
                username TEXT NOT NULL, id TEXT NOT NULL, data TEXT NOT NULL,
                PRIMARY KEY (username, id)
            );
        """)
        with database() as db:
            db.execute("BEGIN IMMEDIATE")
            if "show_prices" not in {col["name"] for col in db.execute("PRAGMA table_info(user_settings)")}:
                db.execute("ALTER TABLE user_settings ADD COLUMN show_prices INTEGER NOT NULL DEFAULT 1")
        install_sharing(app, database)

    @app.after_request
    def headers(response):
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' https://www.instacart.com "
            "https://shopwoodmans.com https://d2lnr5mha7bycj.cloudfront.net; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/")
    def home():
        return render_template("index.html", access_user=g.user if access else None,
                               google_login=bool(google), local_login=local,
                               google_required=bool(google and not local and not g.user))

    @app.errorhandler(RecipeServiceError)
    def recipe_error(_):
        return jsonify(error="TheMealDB is unavailable. Try again or paste your ingredients."), 503

    @app.get("/api/ingredients")
    def ingredients():
        return jsonify(ingredient_names())

    @app.post("/api/recipes")
    def recipes():
        query = request.json.get("query")
        if not isinstance(query, str) or not 2 <= len(query.strip()) <= 80:
            return jsonify(error="Enter a recipe name with 2–80 characters."), 400
        return jsonify(recipes_by_name(query.strip()))

    @app.get("/api/profile")
    def profile():
        user = g.user
        row = database().execute("SELECT zip FROM users WHERE username=?", (user,)).fetchone()
        if not row:
            return jsonify(user=None)
        return jsonify(user=user, zip=row[0], lists=visible_lists(database(), user) if row[0] else [],
                       **price_preference())

    @app.post("/api/onboard")
    def onboard():
        if not g.user or request.json.get("user") != g.user:
            abort(401)
        zipcode = request.json.get("zip")
        if not isinstance(zipcode, str) or not ZIP.fullmatch(zipcode):
            return jsonify(error="Enter a 5-digit ZIP code."), 400
        with database() as db:
            db.execute("UPDATE users SET zip=? WHERE username=? AND zip=''", (zipcode, g.user))
        return profile()

    @app.post("/api/account/<action>")
    def account(action):
        if access or (not local and action != "logout"):
            abort(403, "This site uses external sign-in.")
        if action == "logout":
            session.clear()
            g.user = None
            return profile()
        name = request.json.get("user")
        password = request.json.get("password")
        if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{3,32}", name):
            return jsonify(error="Use 3–32 letters, numbers, periods, underscores or dashes."), 400
        name = name.lower()
        if not isinstance(password, str) or not 8 <= len(password) <= 128:
            return jsonify(error="Use a password of 8–128 characters."), 400
        db = database()
        if action == "signup":
            zipcode = request.json.get("zip")
            if not isinstance(zipcode, str) or not ZIP.fullmatch(zipcode):
                return jsonify(error="Enter a 5-digit ZIP code."), 400
            try:
                with db:
                    db.execute("INSERT INTO users VALUES (?,?,?)",
                               (name, generate_password_hash(password), zipcode))
            except sqlite3.IntegrityError:
                return jsonify(error="That username is taken."), 409
        elif action == "login":
            row = db.execute("SELECT password FROM users WHERE username=?", (name,)).fetchone()
            if not row or not row[0] or not check_password_hash(row[0], password):
                return jsonify(error="Check your username and password."), 401
        else:
            abort(404)
        session.clear()
        g.user = session["user"] = name
        session.permanent = True
        return profile()

    def merge_enabled():
        user = g.user
        if not user:
            return True
        row = database().execute(
            "SELECT merge_ingredients FROM user_settings WHERE username=?", (user,)
        ).fetchone()
        return row is None or bool(row[0])

    def price_preference():
        row = database().execute(
            "SELECT show_prices FROM user_settings WHERE username=?", (g.user,)
        ).fetchone()
        # Profiles and settings created before pricing use the default (visible).
        return {"showPrices": False} if row and not row[0] else {}

    @app.route("/api/settings", methods=["GET", "POST"])
    def settings():
        user = g.user
        if not user or (request.method == "POST" and request.json.get("user") != user):
            return jsonify(error="Sign in again to change settings."), 401
        if request.method == "POST":
            fields = ("mergeIngredients", "showPrices")
            if not any(k in request.json for k in fields) or any(
                    k in request.json and not isinstance(request.json[k], bool) for k in fields):
                return jsonify(error="Choose a valid setting."), 400
            with database() as db:
                db.execute("INSERT OR IGNORE INTO user_settings (username) VALUES (?)", (user,))
                db.execute(
                    "UPDATE user_settings SET merge_ingredients=COALESCE(?,merge_ingredients), "
                    "show_prices=COALESCE(?,show_prices) WHERE username=?",
                    (request.json.get("mergeIngredients"), request.json.get("showPrices"), user))
        return jsonify(mergeIngredients=merge_enabled(), **price_preference())

    @app.post("/api/lists/<list_id>")
    def save(list_id):
        user = g.user
        if not user or user != request.json.get("user"):
            return jsonify(error="Sign in again to save changes."), 401
        if not re.fullmatch("[0-9a-f]{24}", list_id):
            abort(400)
        doc = request.json.get("list")
        with database() as db:
            db.execute("BEGIN IMMEDIATE")
            if doc is None:
                db.execute("DELETE FROM lists WHERE username=? AND id=?", (user, list_id))
            else:
                if (not isinstance(doc, dict) or "sharing" in doc or doc.get("id") != list_id
                        or not valid_items(doc.get("items"))
                        or not all(isinstance(doc.get(key, ""), str) for key in ("recipe", "store", "name"))
                        or not isinstance(doc.get("zip"), str) or not ZIP.fullmatch(doc["zip"])):
                    abort(400)
                if db.execute("SELECT 1 FROM list_members WHERE owner=? AND list_id=?",
                              (user, list_id)).fetchone():
                    return jsonify(error="Reopen this shared list to make changes."), 409
                db.execute("INSERT INTO lists VALUES (?,?,?) ON CONFLICT(username,id) "
                           "DO UPDATE SET data=excluded.data", (user, list_id, json.dumps(doc)))
                if request.json.get("rememberZip") and doc.get("store"):
                    db.execute("UPDATE users SET zip=? WHERE username=?", (doc["zip"], user))
        return jsonify(saved=True)

    def recipe_items(*, cleanup):
        text = request.json.get("recipe")
        if not isinstance(text, str) or len(text) > 8500:
            raise ValueError("Paste up to 40 ingredients.")
        return parse_recipe(text, merge=merge_enabled(), cleanup=cleanup)

    @app.post("/api/cleanup")
    def cleanup():
        try:
            return jsonify(lines=[cleaned_line(item) for item in recipe_items(cleanup=True)])
        except ValueError as err:
            return jsonify(error=str(err)), 400

    @app.post("/api/build")
    def build():
        zipcode = request.json.get("zip")
        if not zipcode and g.user:
            zipcode = database().execute("SELECT zip FROM users WHERE username=?",
                                         (g.user,)).fetchone()[0]
        if not isinstance(zipcode, str) or not ZIP.fullmatch(zipcode):
            return jsonify(error="Enter a 5-digit ZIP code."), 400
        clean = request.json.get("cleanup") is True
        try:
            items = recipe_items(cleanup=clean)
        except ValueError as err:
            return jsonify(error=str(err)), 400
        if not items:
            return jsonify(error="Cleanup skipped cooking water. Add an ingredient to build a list."), 400
        for item in items:
            if clean:
                item["label"] = cleaned_line(item)
            item["url"] = search_url(item["query"])
            if need := purchase_need(item):
                item["need"] = need
        return Response(stream(app, zipcode, items, request.json.get("reuse")),
                        mimetype="application/x-ndjson",
                        headers={"X-Accel-Buffering": "no"})

    @app.post("/api/export")
    def export():
        rows = request.json.get("rows")
        if not isinstance(rows, list) or not 1 <= len(rows) <= 40:
            abort(400)
        for row in rows:
            if not isinstance(row, dict) or not all(
                isinstance(row.get(key), str) and len(row[key]) <= 1500
                for key in ("raw", "product", "image", "place")
            ):
                abort(400)
            if not isinstance(row.get("price", ""), str) or len(row.get("price", "")) > 40:
                abort(400)
        for field in ("total", "note"):
            value = request.json.get(field, "")
            if not isinstance(value, str) or len(value) > 128:
                abort(400)
        html = render_template("offline.html", rows=rows, images=photos(rows),
                               total=request.json.get("total"), note=request.json.get("note"),
                               title=request.json.get("title"), store=request.json.get("store"))
        return Response(html, mimetype="text/html", headers={
            "Content-Disposition": 'attachment; filename="woodmans-list.html"'
        })

    return app


def cached_searches(reuse, zipcode, queries):
    """Only skip searches that belong to this freshly parsed recipe."""
    if not isinstance(reuse, dict) or reuse.get("zip") != zipcode:
        return None, []
    store, saved = reuse.get("store"), reuse.get("queries")
    if (not isinstance(store, str) or not 0 < len(store) <= 300
            or not isinstance(saved, list) or len(saved) > 40
            or not all(isinstance(q, str) for q in saved)):
        return None, []
    return store, [query for query in queries if query in saved]


def stream(app, zipcode, items, reuse=None):
    def line(data):
        return json.dumps(data) + "\n"

    yield line({"id": secrets.token_hex(12), "zip": zipcode, "items": items})
    queries = list(dict.fromkeys(item["query"] for item in items))
    store, cached = cached_searches(reuse, zipcode, queries)
    pending = [query for query in queries if query not in cached]
    if not pending:
        # Reordering or removing items needs neither a browser nor a search slot.
        yield line({"store": store})
        yield line({"done": True})
        return
    if not slots.acquire(blocking=False):
        yield line({"error": "Both searches are busy. Retry in a minute."})
        return
    try:
        results = (lookup(zipcode, pending, cached_store=store, cached_queries=cached)
                   if cached else lookup(zipcode, pending))
        for event in results:
            if "choices" in event:
                event["choices"], event["matched"] = rank(event["query"], event["choices"])
            yield line(event)
        yield line({"done": True})
    except LookupProblem as err:
        yield line({"error": str(err)})
    except Exception:
        app.logger.exception("Store lookup failed")
        yield line({"error": "Couldn’t reach Woodman’s. Check your connection and retry."})
    finally:
        slots.release()


if __name__ == "__main__":
    from waitress import serve
    serve(create_app(access_config=os.getenv("CLOUDFLARE_ACCESS_CONFIG")),
          host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "8000")),
          threads=6)
