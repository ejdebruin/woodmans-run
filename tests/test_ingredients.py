import pytest

from ingredients import parse_recipe, rank


@pytest.mark.parametrize("line,expected", [
    ("1½ cups all-purpose flour", "all-purpose flour"),
    ("1 ½ cups whole milk", "whole milk"),
    ("2 (14-ounce) cans diced tomatoes, drained", "diced tomatoes"),
    ("1.5 lb ground beef", "ground beef"),
    ("1–2 tbsp. finely chopped fresh parsley", "fresh parsley"),
    ("3 cloves of garlic, minced", "garlic"),
    ("2 large eggs", "eggs"),
    ("¼ tsp salt", "salt"),
    ("2% milk", "2% milk"),
    ("1/2 cup sugar", "sugar"),
    ("½ stick unsalted butter, softened", "unsalted butter"),
    ("2 1/2 cups milk", "milk"),
])
def test_parse(line, expected):
    assert parse_recipe(line) == [{"raw": line, "query": expected}]


def test_pasted_recipe():
    lines = parse_recipe("""My salsa
    Ingredients:
    For the sauce:
    • 4 large tomatoes, diced
    - salt and pepper to taste
    Directions:
    Blend everything.
    """)
    assert [item["query"] for item in lines] == ["tomatoes", "salt", "pepper"]


@pytest.mark.parametrize("bad", ["", "milk\n" * 41, "x" * 201])
def test_limits(bad):
    with pytest.raises(ValueError):
        parse_recipe(bad)


def test_skip_poor_match():
    choices = [{"name": "Garlic salt"}, {"name": "Roma Tomato"}]
    assert rank("tomatoes", choices) == (choices[::-1], True)
    assert rank("whole milk", choices)[1] is False
    assert rank("milk", [])[1] is False
