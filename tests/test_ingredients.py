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
    ("1/2 cup brown sugar", "brown sugar"),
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
    assert [item["query"] for item in lines] == ["tomatoes", "salt", "black pepper"]


@pytest.mark.parametrize("line,query,label", [
    ("2 tsp neutral oil", "vegetable oil", "2 tsp vegetable oil"),
    ("1 tbsp Neutral Oil, divided", "vegetable oil", "1 tbsp vegetable oil, divided"),
    ("½ cup neutral-flavored oil", "vegetable oil", "½ cup vegetable oil"),
    ("oil for frying", "vegetable oil", "vegetable oil for frying"),
    ("cooking oil", "vegetable oil", "vegetable oil"),
    ("2 cups flour", "all-purpose flour", "2 cups all-purpose flour"),
    ("1/2 cup sugar", "granulated sugar", "1/2 cup granulated sugar"),
    ("confectioners’ sugar", "powdered sugar", "powdered sugar"),
    ("3 scallions, sliced", "green onions", "3 green onions, sliced"),
    ("1 cup panko", "panko bread crumbs", "1 cup panko bread crumbs"),
])
def test_shopping_defaults(line, query, label):
    assert parse_recipe(line) == [{"raw": line, "query": query, "label": label}]


@pytest.mark.parametrize("specific", [
    "olive oil", "toasted sesame oil", "canola oil", "avocado oil", "peanut oil",
    "neutral oil or butter", "whole wheat flour", "gluten-free flour", "coconut sugar",
    "sugar substitute", "black peppercorns",
])
def test_specific_ingredients_are_preserved(specific):
    assert parse_recipe(specific) == [{"raw": specific, "query": specific}]


def test_checkboxes_and_recipe_controls():
    pasted = ("My cake\n▢Ingredients:\n1x 2x 3x\nUS Customary\nMetric\n"
              "▢\ufe0f\u200b2 cups flour ▢\xa0½ cup sugar\n- [x] 2 eggs\n"
              "✅ 1–2 tsp vanilla extract\n☑️\n▢Instructions\nMix well")
    assert [item["raw"] for item in parse_recipe(pasted)] == [
        "2 cups flour", "½ cup sugar", "2 eggs", "1–2 tsp vanilla extract"]


@pytest.mark.parametrize("bad", ["", "milk\n" * 41, "x" * 201])
def test_limits(bad):
    with pytest.raises(ValueError):
        parse_recipe(bad)


def test_skip_poor_match():
    choices = [{"name": "Garlic salt"}, {"name": "Roma Tomato"}]
    assert rank("tomatoes", choices) == (choices[::-1], True)
    assert rank("whole milk", choices)[1] is False
    assert rank("milk", [])[1] is False
