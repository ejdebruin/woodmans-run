import pytest

from ingredients import parse_recipe


PANCAKES = """Ingredients
For the batter:
2 cups all-purpose flour
1 tbsp baking powder
2 tbsp granulated sugar
2 large eggs
1 ½ cups whole milk
For the topping:
1 cup all-purpose flour
3 tbsp unsalted butter, melted
"""


def test_pancakes_preserve_order_and_original_parts():
    items = parse_recipe(PANCAKES)
    assert len(items) == 6
    assert items[0] == {
        "raw": "3 cups all-purpose flour",
        "query": "all-purpose flour",
        "sources": ["2 cups all-purpose flour", "1 cup all-purpose flour"],
    }
    original = parse_recipe(PANCAKES, merge=False)
    assert len(original) == 7
    assert items[1:] == original[1:5] + original[6:]


@pytest.mark.parametrize("recipe, expected", [
    ("1 cup flour (for crust)\n2 cups plain flour (for topping)", "3 cups all-purpose flour"),
    ("1 cup flour for the dough\n1 c. All Purpose Flour, sifted", "2 cups all-purpose flour"),
    ("½ cup milk\n1/4 c milk\n.25 cups milk", "1 cup milk"),
    ("1½ cups sugar\n1 1/2 cups granulated sugar", "3 cups granulated sugar"),
    ("⅓ cup rice\n2/3 cup rice", "1 cup rice"),
    ("1-1/2 cups milk\n1.25 cups milk", "2 3/4 cups milk"),
    ("1 tablespoon neutral oil\n3 tsp. vegetable oil", "2 tbsp vegetable oil"),
    ("2 tbsp butter, melted\n½ cup butter, softened", "5/8 cup butter"),
    ("1 lb ground beef\n8 ounces ground beef", "1 1/2 lb ground beef"),
    ("500g beef\n0.5 kg beef", "1 kg beef"),
    ("250ml milk\n0.75 liters milk", "1 l milk"),
    ("1 large egg\n2 large eggs", "3 large eggs"),
    ("1 egg\n1 egg", "2 eggs"),
    ("2 cloves garlic, minced\n1 garlic clove", "3 cloves garlic"),
    ("1 can diced tomatoes\n2 cans diced tomatoes", "3 cans diced tomatoes"),
])
def test_compatible_amounts(recipe, expected):
    item, = parse_recipe(recipe)
    assert item["raw"] == expected
    assert item["sources"] == recipe.splitlines()


@pytest.mark.parametrize("recipe", [
    "1 cup flour\n2 cups bread flour",
    "1 cup granulated sugar\n1 cup brown sugar",
    "1 cup milk\n1 cup 2% milk",
    "1 cup flour\n200g flour",
    "1 tbsp salt\nsalt to taste",
    "1–2 tsp salt\n1 tsp salt",
    "1 to 2 cups milk\n2 cups milk",
    "2% milk\n2% milk",
    "1 cup flour, optional\n2 cups flour",
    "1 (14 oz) can tomatoes\n2 (28 oz) cans tomatoes",
    "1 large egg\n2 small eggs",
    "1 cup salted butter\n1 cup unsalted butter",
    "1 oz lemon juice\n1 fl oz lemon juice",
    "2 cups milk\n1/0 cup milk",
    "1 cup olive oil\n1 cup vegetable oil",
])
def test_avoid_unreliable_totals(recipe):
    assert parse_recipe(recipe) == parse_recipe(recipe, merge=False)
