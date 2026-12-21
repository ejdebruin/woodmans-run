import pytest

from app import create_app
from ingredients import parse_recipe
import recipes


@pytest.fixture()
def client(tmp_path):
    recipes.ingredient_names.cache_clear()
    yield create_app(str(tmp_path)).test_client()
    recipes.ingredient_names.cache_clear()


def test_catalog_cache_and_duplicates(monkeypatch, client):
    calls = []

    def fake_fetch(endpoint, params):
        calls.append((endpoint, params))
        return [{"strIngredient": value} for value in [" Milk", "milk", "Flour", None]]

    monkeypatch.setattr(recipes, "fetch", fake_fetch)
    for _ in range(2):
        assert client.get("/api/ingredients").json == ["flour", "milk"]
    assert calls == [("list", {"i": "list"})]


def test_measured_recipe(monkeypatch, client):
    def fake_fetch(endpoint, params):
        assert (endpoint, params) == ("search", {"s": "pancakes"})
        return [{"strMeal": "Pancakes", "strIngredient1": "Flour", "strMeasure1": "100g ",
                 "strIngredient2": "Milk", "strMeasure2": "300ml ",
                 "strIngredient3": "Sunflower Oil", "strMeasure3": "1 tbls",
                 "strIngredient4": "Sugar", "strMeasure4": "to serve",
                 "strIngredient5": None, "strIngredient6": "Berries"}]
    monkeypatch.setattr(recipes, "fetch", fake_fetch)
    dish, = client.post("/api/recipes", json={"query": " pancakes "}).json
    assert dish["name"] == "Pancakes"
    assert dish["lines"] == ["100g Flour", "300ml Milk", "1 tbls Sunflower Oil",
                             "Sugar, to serve", "Berries"]
    assert [i["query"] for i in parse_recipe("\n".join(dish["lines"]))] == [
        "all-purpose flour", "milk", "sunflower oil", "granulated sugar", "berries"]


def test_service_errors_and_validation(client, monkeypatch):
    def offline(*_):
        raise recipes.RecipeServiceError
    monkeypatch.setattr(recipes, "fetch", offline)
    for query in [None, " ", "x" * 81]:
        assert client.post("/api/recipes", json={"query": query}).status_code == 400
    assert client.post("/api/recipes", json={"query": "toast"}).status_code == 503
    assert client.get("/api/ingredients").status_code == 503
    monkeypatch.setattr(recipes, "fetch", lambda *_: [])
    assert client.post("/api/recipes", json={"query": "nothing"}).json == []
