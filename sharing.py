"""Per-list invitations and serialized changes from household members."""
import json
import re
import secrets
import time

from flask import abort, g, jsonify, request
from pricing import valid_price, valid_purchase


def read_list(db, owner, list_id, user, data=None):
    key = (owner, list_id)
    if data is None:
        row = db.execute("SELECT data FROM lists WHERE username=? AND id=?", key).fetchone()
        if not row:
            abort(404)
        data = row[0]
    members = [row[0] for row in db.execute(
        "SELECT member FROM list_members WHERE owner=? AND list_id=? ORDER BY member", key)]
    if user != owner and user not in members:
        abort(404)
    doc = json.loads(data)
    doc.pop("sharing", None)
    invite = None
    if user == owner:
        invite = db.execute("SELECT code FROM list_invites WHERE owner=? AND list_id=? AND expires>?",
                            (*key, time.time())).fetchone()
    if members or invite:
        doc["sharing"] = dict(owner=owner, count=len(members))
        if user == owner:
            doc["sharing"].update(members=members, code=invite[0] if invite else None)
    return doc


def visible_lists(db, user):
    rows = db.execute("""
        SELECT username, id, data FROM lists WHERE username=? OR EXISTS (
            SELECT 1 FROM list_members WHERE owner=lists.username AND list_id=lists.id AND member=?
        ) ORDER BY rowid DESC
    """, (user, user))
    return [read_list(db, owner, list_id, user, data) for owner, list_id, data in rows]


def valid_items(items):
    if not isinstance(items, list) or not 1 <= len(items) <= 40:
        return False
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("raw"), str):
            return False
        if any(not isinstance(item.get(key, ""), str) for key in ("label", "query", "url", "problem")):
            return False
        choices = item.get("choices", [])
        if not isinstance(choices, list) or len(choices) > 10 or not all(
                isinstance(p, dict) and ("price" not in p or valid_price(p["price"]))
                and all(isinstance(p.get(key, ""), str)
                    for key in ("name", "size", "aisle", "shelf", "department", "image"))
                for p in choices):
            return False
        sources = item.get("sources", [])
        if not isinstance(sources, list) or not all(isinstance(s, str) for s in sources):
            return False
        index = item.get("index", -1)
        if type(index) is not int or not -1 <= index < len(choices):
            return False
        if "buyMilli" in item and not valid_purchase(item, item["buyMilli"]):
            return False
    return True


def edit_items(doc, body):
    items = doc["items"]
    if body["action"] == "append":
        extra = body.get("items")
        if not valid_items(extra):
            abort(400)
        if body.get("store") != doc.get("store") or body.get("zip") != doc.get("zip"):
            return "The store changed. Check the ZIP and try again."
        if len(items) + len(extra) > 40:
            return "This list would exceed 40 items. Add fewer ingredients."
        items.extend(extra)
        doc["recipe"] = "\n".join([doc.get("recipe", ""), *(i["raw"] for i in extra)]).strip()
        return
    # The original array order is stable. Sorting by aisle only changes the display.
    pos = body.get("position")
    if type(pos) is not int or not 0 <= pos < len(items):
        abort(400)
    item = items[pos]
    if item["raw"] != body.get("raw"):
        return "This item changed. Reopen the list and try again."
    if body["action"] == "check":
        if not isinstance(body.get("checked"), bool):
            abort(400)
        item["checked"] = body["checked"]
    elif body["action"] == "quantity":
        if body.get("index") != item.get("index"):
            return "The product changed. Check the quantity and try again."
        if not valid_purchase(item, body.get("buyMilli")):
            abort(400)
        item["buyMilli"] = body["buyMilli"]
    else:
        index = body.get("index")
        if type(index) is not int or not -1 <= index < len(item.get("choices", [])):
            abort(400)
        if item.get("index") != index:
            item.pop("buyMilli", None)
        item.update(index=index, checked=False)


def install_sharing(app, database):
    database().executescript("""
        CREATE TABLE IF NOT EXISTS list_members (
            owner TEXT NOT NULL, list_id TEXT NOT NULL,
            member TEXT NOT NULL REFERENCES users(username),
            PRIMARY KEY(owner, list_id, member),
            FOREIGN KEY(owner, list_id) REFERENCES lists(username,id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS list_invites (
            owner TEXT NOT NULL, list_id TEXT NOT NULL,
            code TEXT NOT NULL UNIQUE, expires INTEGER NOT NULL,
            PRIMARY KEY(owner, list_id),
            FOREIGN KEY(owner, list_id) REFERENCES lists(username,id) ON DELETE CASCADE
        );
    """)

    @app.before_request
    def authorize_sharing():
        if request.endpoint in ("join_list", "collaborate"):
            if not g.user or (request.method == "POST" and request.json.get("user") != g.user):
                abort(401)

    @app.post("/api/join")
    def join_list():
        code = request.json.get("code")
        if not isinstance(code, str):
            abort(400)
        with database() as db:
            db.execute("BEGIN IMMEDIATE")
            invite = db.execute("SELECT owner, list_id FROM list_invites WHERE code=? AND expires>?",
                                (code.strip().upper(), time.time())).fetchone()
            if not invite:
                return jsonify(error="This invite code is invalid, expired or already used."), 404
            owner, list_id = invite
            if owner == g.user or db.execute(
                    "SELECT 1 FROM list_members WHERE owner=? AND list_id=? AND member=?",
                    (owner, list_id, g.user)).fetchone():
                return jsonify(error="This list is already in My lists."), 409
            db.execute("INSERT INTO list_members VALUES (?,?,?)", (owner, list_id, g.user))
            db.execute("DELETE FROM list_invites WHERE owner=? AND list_id=?", (owner, list_id))
            return jsonify(read_list(db, owner, list_id, g.user))

    @app.route("/api/household/<owner>/<list_id>", methods=["GET", "POST"])
    def collaborate(owner, list_id):
        if not re.fullmatch("[0-9a-f]{24}", list_id):
            abort(404)
        key = (owner, list_id)
        with database() as db:
            if request.method == "GET":
                return jsonify(read_list(db, owner, list_id, g.user))
            db.execute("BEGIN IMMEDIATE")
            doc = read_list(db, owner, list_id, g.user)
            doc.pop("sharing", None)
            body = request.json
            action = body.get("action")
            if action in ("check", "choose", "append", "quantity"):
                error = edit_items(doc, body)
                if error:
                    return jsonify(error=error), 409
                data = json.dumps(doc)
                if len(data) > app.config["MAX_CONTENT_LENGTH"]:
                    return jsonify(error="This list is full. Start another list."), 413
                db.execute("UPDATE lists SET data=? WHERE username=? AND id=?", (data, *key))
            elif action == "leave" and owner != g.user:
                db.execute("DELETE FROM list_members WHERE owner=? AND list_id=? AND member=?",
                           (*key, g.user))
                return jsonify(left=True)
            elif owner != g.user:
                abort(403)
            elif action == "invite":
                db.execute("INSERT OR REPLACE INTO list_invites VALUES (?,?,?,?)",
                           (*key, secrets.token_hex(8).upper(), int(time.time()) + 86400))
            elif action == "cancel":
                db.execute("DELETE FROM list_invites WHERE owner=? AND list_id=?", key)
            elif action == "remove" and isinstance(body.get("member"), str):
                db.execute("DELETE FROM list_members WHERE owner=? AND list_id=? AND member=?",
                           (*key, body["member"]))
            else:
                abort(400)
            return jsonify(read_list(db, owner, list_id, g.user))
