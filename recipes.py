"""Read ingredient names and measured recipes from TheMealDB's development API."""
from functools import lru_cache
from http.client import HTTPSConnection, HTTPException
import json
import os
import re
from urllib.parse import quote, urlencode


class RecipeServiceError(Exception):
    pass


def fetch(endpoint, params):
    key = quote(os.environ.get("MEALDB_KEY") or "1", safe="")
    connection = HTTPSConnection("www.themealdb.com", timeout=6)
    try:
        connection.request("GET", f"/api/json/v1/{key}/{endpoint}.php?{urlencode(params)}")
        response = connection.getresponse()
        if response.status != 200:
            raise RecipeServiceError
        body = json.loads(response.read(2_000_000))
        if not isinstance(body, dict) or "meals" not in body:
            raise RecipeServiceError
        rows = body["meals"] or []
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise RecipeServiceError
        return rows
    except (HTTPException, OSError, ValueError) as exc:
        raise RecipeServiceError from exc
    finally:
        connection.close()


def clean(value):
    return " ".join(value.split()) if isinstance(value, str) else ""


@lru_cache(maxsize=1)
def ingredient_names():
    rows = fetch("list", {"i": "list"})
    names = {clean(row.get("strIngredient")).lower() for row in rows}
    if not names - {""}:
        raise RecipeServiceError
    return sorted(name for name in names if 1 < len(name) <= 70)


def recipes_by_name(query):
    results = []
    for row in fetch("search", {"s": query}):
        name = clean(row.get("strMeal"))
        lines = []
        for i in range(1, 21):
            ingredient = clean(row.get(f"strIngredient{i}"))
            if not ingredient:
                continue
            amount = clean(row.get(f"strMeasure{i}"))
            # Some recipes use these fields for serving instructions.
            if re.match(r"^(?:to |for |as |optional|a little|a few|pinch|handful|garnish)", amount, re.I):
                line = f"{ingredient}, {amount}"
            else:
                line = f"{amount} {ingredient}".strip()
            lines.append(line)
        if name and lines and all(len(line) <= 200 for line in lines):
            results.append({"name": name, "lines": lines})
    return results[:12]
