from pathlib import Path

import pytest

from ingredients import cleaned_line, parse_recipe, rank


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
    "butter flavored oil", "whole wheat flour", "gluten-free flour", "coconut sugar",
    "sugar substitute", "black peppercorns",
])
def test_specific_ingredients_are_preserved(specific):
    assert parse_recipe(specific) == [{"raw": specific, "query": specific}]


@pytest.mark.parametrize("line, expected", [
    ("neutral oil or butter", "vegetable oil"),
    ("1 tbsp soy sauce or oyster sauce", "soy sauce"),
    ("8 ounces fresh or canned pineapple chunks", "fresh pineapple chunks"),
    ("2 red or green bell peppers", "red bell peppers"),
    ("1 cup fresh or frozen blueberries", "fresh blueberries"),
    ("1 large or small onion", "onion"),
    ("1 or 2 teaspoons salt", "salt"),
    ("2 boneless, skinless chicken breasts cut into cubes", "boneless skinless chicken breasts"),
    ("1 chicken breast sliced thinly", "chicken breast"),
    ("1 chicken breast strips", "chicken breast strips"),
    ("2 cups gluten-free bread flour or rice flour", "gluten-free bread flour"),
    ("1 [chili garlic sauce](https://example.org/wiki/Sauce_(chili))", "chili garlic sauce"),
    ("1 cup [roasted orange peppers](/peppers)", "roasted orange peppers"),
])
def test_specific_names_and_first_alternative(line, expected):
    item, = parse_recipe(line)
    assert item["query"] == expected
    assert parse_recipe(cleaned_line(item))[0]["query"] == expected


@pytest.mark.parametrize("line", [
    "2 (14-ounce) cans diced tomatoes", "1 cup flour, optional", "2 large eggs",
    "2% milk", "1 garlic clove", "1 cup plus 2 tsp sugar", "1–2 cups milk",
])
def test_cleanup_keeps_important_qualifiers(line):
    item, = parse_recipe(line)
    assert cleaned_line(item) == line


def test_cleanup_skips_only_cooking_water():
    recipe = ("1 tsp water\n1 cup cold tap water\n2 tbsp HOT WATER, divided\n"
              "½ cup boiling water (for mixing)\nwater at room temperature\n"
              "coconut water\nwater chestnuts\nbottled water\nsparkling water\nrose water")
    assert [item["query"] for item in parse_recipe(recipe, cleanup=True)] == [
        "coconut water", "water chestnuts", "bottled water", "sparkling water", "rose water"]
    assert parse_recipe("water") == [{"raw": "water", "query": "water"}]


def test_pineapple_chicken_recipe():
    text = (Path(__file__).parent / "fixtures/pineapple-chicken.md").read_text(encoding="utf-8")
    separate = parse_recipe(text, merge=False)
    assert len(separate) == 19
    assert [item["query"] for item in separate] == [
        "boneless skinless chicken breast", "water", "cornstarch", "vegetable oil",
        "soy sauce", "pineapple juice", "chicken stock", "granulated sugar", "soy sauce",
        "mirin", "chili garlic sauce", "white pepper", "vegetable oil", "fresh ginger",
        "garlic", "red bell pepper", "green bell pepper", "fresh pineapple chunks", "cornstarch",
    ]
    merged = parse_recipe(text, cleanup=True)
    lines = [cleaned_line(item) for item in merged]
    assert lines == [
        "1 lb boneless skinless chicken breast", "5 tsp cornstarch",
        "8 tsp vegetable oil", "6 1/2 tsp soy sauce", "½ cup pineapple juice",
        "¼ cup chicken stock", "1 tbsp granulated sugar", "1 tbsp mirin",
        "½ tbsp chili garlic sauce", "⅛ tsp white pepper", "½ tsp fresh ginger",
        "2 tsp garlic", "1 cup red bell pepper", "1 cup green bell pepper",
        "8 oz fresh pineapple chunks",
    ]
    assert merged[1]["sources"][-1] == "1 tablespoon cornstarch (mixed with 1 tablespoon water)"
    again = parse_recipe("\n".join(lines))
    assert [item["query"] for item in again] == [item["query"] for item in merged]
    assert [cleaned_line(item) for item in again] == lines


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
