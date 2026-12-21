import sqlite3

import pytest

from app import create_app


@pytest.fixture
def household(tmp_path):
    app = create_app(str(tmp_path))
    clients = {}
    for name in ("cook", "shopper", "visitor"):
        client = app.test_client()
        assert client.post("/api/account/signup", json=dict(
            user=name, password="local-test", zip="53704")).status_code == 200
        clients[name] = client
    doc = {"id":"b" * 24, "zip":"53704", "store":"Test", "recipe":"milk\nrice",
           "items":[{"raw":"milk", "choices":[{"name":"Milk"}]}, {"raw":"rice"}]}
    for user in ("cook", "visitor"):
        clients[user].post("/api/lists/" + doc["id"], json={"user":user, "list":doc})
    return clients, doc, "/api/household/cook/" + doc["id"]


def test_one_time_invite_and_independent_edits(household):
    clients, doc, path = household
    owner, member, visitor = clients.values()
    def edit(user, action, **kwargs):
        return clients[user].post(path, json=dict(user=user, action=action, **kwargs))
    assert member.get(path).status_code == 404
    code = edit("cook", "invite").json["sharing"]["code"]
    assert member.post("/api/join", json=dict(user="shopper", code=code.lower())).status_code == 200
    assert visitor.post("/api/join", json=dict(user="visitor", code=code)).status_code == 404
    assert edit("shopper", "invite").status_code == 403
    assert edit("shopper", "remove", member="cook").status_code == 403
    assert edit("visitor", "check", position=0, raw="milk", checked=True).status_code == 404
    assert edit("shopper", "check", position=0, raw="milk", checked=True).status_code == 200
    result = edit("cook", "check", position=1, raw="rice", checked=True).json
    assert all(item["checked"] for item in result["items"])
    assert edit("shopper", "choose", position=0, raw="milk", index=2).status_code == 400
    result = edit("shopper", "choose", position=0, raw="milk", index=0).json
    assert not result["items"][0]["checked"] and result["items"][1]["checked"]
    assert result["sharing"] == {"owner":"cook", "count":1}
    extra = dict(store="Test", zip="53704", items=[{"raw":"bread"}])
    assert edit("shopper", "append", **dict(extra, store="Wrong")).status_code == 409
    assert edit("shopper", "append", **dict(extra, items=extra["items"]*39)).status_code == 409
    assert edit("shopper", "append", **extra).status_code == 200
    assert owner.get("/api/profile").json["lists"][0]["recipe"] == "milk\nrice\nbread"
    assert visitor.get("/api/profile").json["lists"] == [doc]
    assert owner.post("/api/lists/" + doc["id"], json={"user":"cook", "list":doc}).status_code == 409
    assert edit("cook", "remove", member="shopper").status_code == 200
    assert member.get("/api/profile").json["lists"] == []
    assert edit("shopper", "append", **extra).status_code == 404


def test_invite_lifetime_and_deletion(household, tmp_path):
    clients, doc, path = household
    owner, member, visitor = clients.values()
    def invite():
        return owner.post(path, json=dict(user="cook", action="invite")).json["sharing"]["code"]
    def join(code):
        return member.post("/api/join", json=dict(user="shopper", code=code)).status_code
    code = invite()
    owner.post(path, json=dict(user="cook", action="cancel"))
    assert join(code) == 404
    expired = invite()
    with sqlite3.connect(tmp_path / "lists.sqlite3") as db:
        db.execute("UPDATE list_invites SET expires=0")
    assert join(expired) == 404
    assert join(invite()) == 200
    assert member.post(path, json=dict(user="shopper", action="leave")).json == {"left":True}
    assert member.get(path).status_code == 404
    assert join(invite()) == 200
    unused = invite()
    owner.post("/api/lists/" + doc["id"], json={"user":"cook", "list":None})
    assert join(unused) == 404
    assert member.get("/api/profile").json["lists"] == []


def test_price_snapshots_survive_sharing_and_switching(household):
    clients, doc, path = household
    owner, member, _ = clients.values()
    choices = [
        {"name": "Milk", "price": {"cents": 429, "unit": "package"}},
        {"name": "Organic milk", "price": {"cents": 599, "unit": "package"}},
    ]
    doc["items"][0].update(choices=choices, index=0)
    assert owner.post("/api/lists/" + doc["id"], json={"user":"cook", "list":doc}).status_code == 200
    code = owner.post(path, json=dict(user="cook", action="invite")).json["sharing"]["code"]
    member.post("/api/join", json=dict(user="shopper", code=code))
    change = dict(user="shopper", action="quantity", position=0, raw="milk", index=0)
    for amount in (-1, 1500, "2000", None):
        assert member.post(path, json=dict(change, buyMilli=amount)).status_code == 400
    assert member.post(path, json=dict(change, buyMilli=2000)).status_code == 200
    assert owner.get(path).json["items"][0]["buyMilli"] == 2000
    member.post(path, json=dict(change, action="choose", index=1))
    assert member.post(path, json=dict(change, buyMilli=2000)).status_code == 409
    saved = owner.get("/api/profile").json["lists"][0]["items"][0]
    assert saved["index"] == 1 and saved["choices"] == choices and "buyMilli" not in saved
