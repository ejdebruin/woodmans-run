import json
from pathlib import Path

import pytest

import app
from woodmans import LookupProblem


@pytest.fixture()
def server(tmp_path):
    return app.create_app(str(tmp_path))


def events(response):
    assert response.status_code == 200
    return [json.loads(line) for line in response.data.splitlines()]


def test_build(server, monkeypatch):
    def fake(zipcode, queries):
        assert (zipcode, queries) == ("53704", ["garlic", "granulated sugar", "vegetable oil"])
        yield {"store": "16 - Madison"}
        yield {"query": "garlic", "choices": [{"name": "Garlic", "department": "Produce"}]}
        yield {"query": "granulated sugar", "choices": [{"name": "Baking soda"}]}
        yield {"query": "vegetable oil", "problem": "Search unavailable"}

    monkeypatch.setattr(app, "lookup", fake)
    client = server.test_client()
    results = events(client.post("/api/build", json={
        "zip": "53704", "recipe": "▢ 2 garlic cloves\n▢ 1 cup sugar\n▢ 1 tbsp neutral oil"}))
    assert len(results[0]["items"]) == 3
    oil = results[0]["items"][2]
    assert oil["raw"] == "1 tbsp neutral oil"
    assert oil["label"] == "1 tbsp vegetable oil"
    assert oil["url"].endswith("s?k=vegetable+oil")
    assert results[2]["matched"]
    assert not results[3]["matched"]
    assert "problem" in results[4]
    assert results[-1]["done"]


def test_cleanup_preview_matches_build_without_store_access(server, monkeypatch):
    recipe = (Path(__file__).parent / "fixtures/pineapple-chicken.md").read_text(encoding="utf-8")
    client = server.test_client()
    monkeypatch.setattr(app, "slots", None)
    assert client.post("/api/cleanup", json={"recipe": ""}).status_code == 400
    preview = client.post("/api/cleanup", json={"recipe": recipe}).json["lines"]
    assert len(preview) == 15
    assert preview[1:4] == ["5 tsp cornstarch", "8 tsp vegetable oil", "6 1/2 tsp soy sauce"]
    client.post("/api/account/signup", json=dict(user="cook", password="test-only", zip="53704"))
    client.post("/api/settings", json=dict(user="cook", mergeIngredients=False))
    assert len(client.post("/api/cleanup", json={"recipe": recipe}).json["lines"]) == 18
    client.post("/api/settings", json=dict(user="cook", mergeIngredients=True))
    queries = [item["query"] for item in app.parse_recipe(recipe) if item["query"] != "water"]
    reuse = dict(zip="53704", store="Madison", queries=queries)
    result = events(client.post("/api/build", json=dict(recipe=recipe, cleanup=True, reuse=reuse)))
    items = result[0]["items"]
    assert [item["label"] for item in items] == preview
    assert items[0]["need"] == {"unit": "lb", "amount": 1}
    assert items[3]["need"] == {"unit": "volume", "amount": 6.5}
    assert len(items[3]["sources"]) == 2
    assert result[-1]["done"]


def test_water_only_cleanup_does_not_start_a_search(server, monkeypatch):
    client = server.test_client()
    monkeypatch.setattr(app, "slots", None)
    body = dict(zip="53704", recipe="1 tsp water", cleanup=True)
    assert client.post("/api/cleanup", json=body).json == {"lines": []}
    assert client.post("/api/build", json=body).status_code == 400


def test_cream_cake_cleanup_and_cached_rebuild(server, monkeypatch):
    recipe = (Path(__file__).parent / "fixtures/cream-cake.md").read_text(encoding="utf-8")
    client = server.test_client()
    preview = client.post("/api/cleanup", json={"recipe": recipe}).json["lines"]
    assert len(preview) == 12
    assert preview[2] == "1260 g heavy whipping cream (5 1/4 cups)"
    queries = [item["query"] for item in app.parse_recipe(recipe, merge=False)]
    reuse = dict(zip="53704", store="Madison", queries=queries)
    monkeypatch.setattr(app, "slots", None)
    for text in (recipe, "\n".join(preview)):
        response = events(client.post("/api/build", json=dict(
            recipe=text, cleanup=True, zip="53704", reuse=reuse)))
        items = response[0]["items"]
        assert [item["label"] for item in items] == preview
        cream = items[2]
        if text == recipe:
            assert len(cream["sources"]) == 2
        assert cream["need"]["amount"] == pytest.approx(1260 / 453.59237)
        assert cream["need"]["alternatives"] == [{"unit":"volume", "amount":252}]
        assert response[-1]["done"]


def test_rebuild_uses_no_search_slot_for_cached_queries(server, monkeypatch):
    monkeypatch.setattr(app, "slots", None)
    client = server.test_client()
    reuse = dict(zip="53704", store="Madison", queries=["garlic", "all-purpose flour", "rice"])
    results = events(client.post("/api/build", json=dict(
        zip="53704", recipe="1 lb flour\n2 lb flour\ngarlic", reuse=reuse)))
    assert results[1:] == [{"store": "Madison"}, {"done": True}]
    flour, garlic = results[0]["items"]
    assert flour["sources"] == ["1 lb flour", "2 lb flour"]
    assert flour["need"] == {"unit": "lb", "amount": 3}
    assert garlic["query"] == "garlic"


@pytest.mark.parametrize("branch", ["Madison", "Other store"])
def test_rebuild_searches_only_missing_queries_at_same_store(server, monkeypatch, branch):
    from unittest.mock import MagicMock
    import woodmans

    searched = []
    def search(page, query, store):
        searched.append(query)
        return [{"name": query}]

    monkeypatch.setattr(woodmans, "sync_playwright", MagicMock())
    monkeypatch.setattr(woodmans, "choose_store", lambda page, zipcode: branch)
    monkeypatch.setattr(woodmans, "search", search)
    reuse = dict(zip="53704", store="Madison", queries=["vegetable oil", "garlic", "milk"])
    results = events(server.test_client().post("/api/build", json=dict(
        zip="53704", recipe="garlic\nneutral oil\nrice\nrice\neggs", reuse=reuse)))
    assert results[1] == {"store": branch}
    assert searched == (["rice", "eggs"] if branch == "Madison"
                        else ["rice", "eggs", "garlic", "vegetable oil"])
    assert [event["query"] for event in results[2:-1]] == searched
    assert results[-1]["done"]


@pytest.mark.parametrize("reuse", [
    dict(zip="53711", store="Other", queries=["garlic"]),
    dict(zip="53704", store="", queries=["garlic"]),
    dict(zip="53704", store="Madison", queries=[{}]),
    None,
])
def test_rebuild_ignores_invalid_or_different_zip_cache(server, monkeypatch, reuse):
    def fake(zipcode, queries):
        assert queries == ["garlic"]
        yield {"store": "Madison"}
        yield {"query": "garlic", "choices": []}

    monkeypatch.setattr(app, "lookup", fake)
    results = events(server.test_client().post("/api/build", json=dict(
        zip="53704", recipe="garlic", reuse=reuse)))
    assert results[2]["query"] == "garlic"
    assert results[-1]["done"]


def test_account_sync_and_isolation(server, monkeypatch):
    first = server.test_client()
    second = server.test_client()
    credentials = dict(user="cook", password="local-test", zip="53704")
    assert first.post("/api/account/signup", json=credentials).status_code == 200
    assert first.post("/api/account/signup", json=credentials).status_code == 409
    doc = {"id": "a" * 24, "items": [{"raw": "sugar"}], "store": "Test", "zip": "53711"}
    url = "/api/lists/" + doc["id"]
    save = dict(user="cook", list=doc, rememberZip=True)
    assert first.post(url, json=save).status_code == 200
    assert second.get("/api/profile").json == {"user": None}
    assert second.post(url, json=save).status_code == 401
    assert second.post("/api/account/login", json=dict(credentials, password="incorrect")).status_code == 401
    assert second.post("/api/account/login", json=credentials).json == {
        "user": "cook", "lists": [doc], "zip": "53711"}

    def unavailable(zipcode, queries):
        assert zipcode == "53711"
        raise LookupProblem("Try another ZIP.")

    monkeypatch.setattr(app, "lookup", unavailable)
    result = events(second.post("/api/build", json={"recipe": "sugar"}))
    assert result[-1]["error"] == "Try another ZIP."
    assert second.post("/api/account/logout", json={}).json == {"user": None}
    second.post("/api/account/signup", json=dict(credentials, user="another"))
    assert second.post(url, json=save).status_code == 401
    assert second.get("/api/profile").json["lists"] == []
    first.post(url, json={"user": "cook", "list": None})
    assert first.get("/api/profile").json["lists"] == []


def test_request_guards(server):
    client = server.test_client()
    assert client.post("/api/build", json={"recipe": "rice", "zip": "123"}).status_code == 400
    assert client.post("/api/build", json={"recipe": "", "zip": "53704"}).status_code == 400
    assert client.post("/api/build", data="not json").status_code == 403
    assert client.post("/api/build", json={}, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403


def test_merge_setting_persists_across_devices_and_is_scoped_to_user(server, monkeypatch):
    monkeypatch.setattr(app, "lookup", lambda zipcode, queries: iter([{"store": "Test"}]))
    first = server.test_client()
    phone = server.test_client()
    settings = "/api/settings"
    body = {"user": "cook", "mergeIngredients": False}
    credentials = dict(user="cook", password="local-test", zip="53704")

    def build(client):
        return events(client.post("/api/build", json={
            "zip": "53704", "recipe": "2 cups flour\n1 cup all-purpose flour"}))[0]["items"]

    assert build(first)[0]["raw"] == "3 cups all-purpose flour"
    assert first.post(settings, json=body).status_code == 401
    first.post("/api/account/signup", json=credentials)
    assert first.get(settings).json == {"mergeIngredients": True}
    assert first.post(settings, json=dict(body, mergeIngredients="false")).status_code == 400
    assert first.post(settings, json=body).json == {"mergeIngredients": False}
    phone.post("/api/account/login", json=credentials)
    assert phone.get(settings).json == {"mergeIngredients": False}
    assert len(build(phone)) == 2
    phone.post(settings, json=dict(body, mergeIngredients=True))
    assert len(build(first)) == 1
    first.post(settings, json=body)
    phone.post("/api/account/signup", json=dict(credentials, user="other"))
    assert phone.post(settings, json=body).status_code == 401
    assert len(build(phone)) == 1
    assert len(build(first)) == 2


def test_portable_list(server):
    client = server.test_client()
    row = dict(raw="<script>never</script>", product="Flour", place="Shelf C01",
               checked=True, image="https://example.org/foreign.png")
    response = client.post("/api/export", json=dict(title="Bread", store="Test", rows=[row]))
    assert response.status_code == 200
    assert "attachment" in response.headers["Content-Disposition"]
    assert b"Shelf C01" in response.data
    assert b"checked" in response.data
    assert b"<script>" not in response.data and b"example.org" not in response.data
    assert client.post("/api/export", json={"rows": [{}]}).status_code == 400


def test_price_preferences_and_export(server):
    client = server.test_client()
    client.post("/api/account/signup", json=dict(user="cook", password="test-only", zip="53704"))
    client.post("/api/settings", json=dict(user="cook", mergeIngredients=False))
    response = client.post("/api/settings", json=dict(user="cook", showPrices=False))
    assert response.json == dict(mergeIngredients=False, showPrices=False)
    assert client.get("/api/profile").json["showPrices"] is False
    assert client.post("/api/settings", json=dict(user="cook", showPrices="yes")).status_code == 400
    client.post("/api/settings", json=dict(user="cook", showPrices=True))
    assert client.get("/api/profile").json.get("showPrices", True)
    row = dict(raw="Milk", product="Whole milk", image="", place="Dairy", price="$4.29")
    result = client.post("/api/export", json=dict(rows=[row], total="$4.29"))
    assert result.data.count(b"$4.29") == 2 and b"Estimated total" in result.data
