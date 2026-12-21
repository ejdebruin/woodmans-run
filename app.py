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

from ingredients import parse_recipe, rank
from offline import photos
from recipes import RecipeServiceError, ingredient_names, recipes_by_name
from woodmans import LookupProblem, lookup, search_url

slots = BoundedSemaphore(2)
ZIP = re.compile(r"[0-9]{5}")


def database():
    if "db" not in g:
        g.db = sqlite3.connect(Path(g.root) / "lists.sqlite3")
        g.db.row_factory = sqlite3.Row
    return g.db


def create_app(instance=None):
    app = Flask(__name__, instance_path=instance)
    root = Path(app.instance_path)
    root.mkdir(exist_ok=True, parents=True)
    key = root / "session.key"
    if not key.exists():
        key.write_bytes(secrets.token_bytes(32))
    app.config.update(SECRET_KEY=key.read_bytes(), MAX_CONTENT_LENGTH=512 * 1024,
                      SESSION_COOKIE_SAMESITE="Lax",
                      SESSION_COOKIE_SECURE=os.getenv("HTTPS_ONLY") == "1")

    @app.before_request
    def prepare():
        g.root = root
        if request.method == "POST":
            if not request.is_json or request.headers.get("Sec-Fetch-Site") == "cross-site":
                abort(403)
            if not isinstance(request.json, dict):
                abort(400)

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
            CREATE TABLE IF NOT EXISTS user_settings (
                username TEXT PRIMARY KEY REFERENCES users(username),
                merge_ingredients INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS lists (
                username TEXT NOT NULL, id TEXT NOT NULL, data TEXT NOT NULL,
                PRIMARY KEY (username, id)
            );
        """)

    @app.after_request
    def headers(response):
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' https://www.instacart.com "
            "https://shopwoodmans.com https://d2lnr5mha7bycj.cloudfront.net; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/")
    def home():
        return render_template("index.html")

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
        user = session.get("user")
        row = database().execute("SELECT zip FROM users WHERE username=?", (user,)).fetchone()
        if not row:
            return jsonify(user=None)
        rows = database().execute("SELECT data FROM lists WHERE username=? ORDER BY rowid DESC", (user,))
        return jsonify(user=user, zip=row[0], lists=[json.loads(entry[0]) for entry in rows])

    @app.post("/api/account/<action>")
    def account(action):
        if action == "logout":
            session.clear()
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
            if not row or not check_password_hash(row[0], password):
                return jsonify(error="Check your username and password."), 401
        else:
            abort(404)
        session.clear()
        session["user"] = name
        session.permanent = True
        return profile()

    def merge_enabled():
        user = session.get("user")
        if not user:
            return True
        row = database().execute(
            "SELECT merge_ingredients FROM user_settings WHERE username=?", (user,)
        ).fetchone()
        return row is None or bool(row[0])

    @app.route("/api/settings", methods=["GET", "POST"])
    def settings():
        user = session.get("user")
        if not user or (request.method == "POST" and request.json.get("user") != user):
            return jsonify(error="Sign in again to change settings."), 401
        if request.method == "POST":
            enabled = request.json.get("mergeIngredients")
            if not isinstance(enabled, bool):
                return jsonify(error="Select whether to merge ingredients."), 400
            with database() as db:
                db.execute(
                    "INSERT INTO user_settings (username, merge_ingredients) VALUES (?, ?) "
                    "ON CONFLICT(username) DO UPDATE SET merge_ingredients=excluded.merge_ingredients",
                    (user, enabled))
        return jsonify(mergeIngredients=merge_enabled())

    @app.post("/api/lists/<list_id>")
    def save(list_id):
        user = session.get("user")
        if not user or user != request.json.get("user"):
            return jsonify(error="Sign in again to save changes."), 401
        if not re.fullmatch("[0-9a-f]{24}", list_id):
            abort(400)
        doc = request.json.get("list")
        with database() as db:
            if doc is None:
                db.execute("DELETE FROM lists WHERE username=? AND id=?", (user, list_id))
            else:
                if (not isinstance(doc, dict) or doc.get("id") != list_id
                        or not isinstance(doc.get("items"), list) or not 1 <= len(doc["items"]) <= 40
                        or not isinstance(doc.get("zip"), str) or not ZIP.fullmatch(doc["zip"])):
                    abort(400)
                db.execute("INSERT INTO lists VALUES (?,?,?) ON CONFLICT(username,id) "
                           "DO UPDATE SET data=excluded.data", (user, list_id, json.dumps(doc)))
                if request.json.get("rememberZip") and doc.get("store"):
                    db.execute("UPDATE users SET zip=? WHERE username=?", (doc["zip"], user))
        return jsonify(saved=True)

    @app.post("/api/build")
    def build():
        zipcode = request.json.get("zip")
        if not zipcode and session.get("user"):
            zipcode = database().execute("SELECT zip FROM users WHERE username=?",
                                         (session["user"],)).fetchone()[0]
        if not isinstance(zipcode, str) or not ZIP.fullmatch(zipcode):
            return jsonify(error="Enter a 5-digit ZIP code."), 400
        text = request.json.get("recipe")
        if not isinstance(text, str) or len(text) > 8500:
            return jsonify(error="Paste up to 40 ingredients."), 400
        try:
            items = parse_recipe(text, merge=merge_enabled())
        except ValueError as err:
            return jsonify(error=str(err)), 400
        for item in items:
            item["url"] = search_url(item["query"])
        return Response(stream(app, zipcode, items), mimetype="application/x-ndjson",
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
        html = render_template("offline.html", rows=rows, images=photos(rows),
                               title=request.json.get("title"), store=request.json.get("store"))
        return Response(html, mimetype="text/html", headers={
            "Content-Disposition": 'attachment; filename="woodmans-list.html"'
        })

    return app


def stream(app, zipcode, items):
    def line(data):
        return json.dumps(data) + "\n"

    yield line({"id": secrets.token_hex(12), "zip": zipcode, "items": items})
    if not slots.acquire(blocking=False):
        yield line({"error": "Both searches are busy. Retry in a minute."})
        return
    try:
        for event in lookup(zipcode, [item["query"] for item in items]):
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
    serve(create_app(), host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "8000")),
          threads=6)
