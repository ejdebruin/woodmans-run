"""Conservative, line-oriented parsing. Always keep the original for shopping."""
import re

FRACTIONS = "¼½¾⅐⅑⅒⅓⅔⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞"
NUMBER = rf"(?:\d+\s*/\s*\d+|(?:\d*\.\d+|\d+)(?:[ -]\d+/\d+| *[{FRACTIONS}])?|[{FRACTIONS}])"
AMOUNT = rf"{NUMBER}(?:\s*(?:[-–—]|to)\s*{NUMBER})?"
UNIT = (r"(?:cups?|c|tbsp?s?|tbls?p?s?|tablespoons?|tsps?|teaspoons?|fl\.? oz|ounces?|oz|pounds?|lbs?|"
        r"kilograms?|kg|grams?|g|ml|milliliters?|liters?|l|quarts?|pints?|gallons?|"
        r"pinch(?:es)?|dash(?:es)?|cans?|jars?|bags?|boxes|box|packages?|packets?|pkg|"
        r"bunch(?:es)?|handfuls?|sticks?|slices?|heads?|sprigs?|stalks?|cloves?)\b\.?")
PREFIX = re.compile(rf"^(?:about\s+)?(?:{AMOUNT}|an?\b)\s*(?:[- ]?{UNIT}\s*){{0,2}}(?:of\s+)?", re.I)
PREP = re.compile(r"^(?:(?:finely|coarsely|roughly|thinly|freshly|chopped|grated|peeled|"
                  r"sliced|softened|melted|divided|large|small|medium|ripe|packed|sifted)\s+)+", re.I)

# Match the whole ingredient after extracting measures and notes. A phrase like
# "extra virgin olive oil" or "gluten-free flour" must not match its last word.
DEFAULTS = {
    "oil": "vegetable oil",
    "neutral oil": "vegetable oil",
    "cooking oil": "vegetable oil",
    "frying oil": "vegetable oil",
    "flour": "all-purpose flour",
    "plain flour": "all-purpose flour",
    "ap flour": "all-purpose flour",
    "sugar": "granulated sugar",
    "white sugar": "granulated sugar",
    "icing sugar": "powdered sugar",
    "confectioners sugar": "powdered sugar",
    "bicarbonate of soda": "baking soda",
    "ground pepper": "ground black pepper",
    "scallion": "green onion",
    "scallions": "green onions",
    "minced beef": "ground beef",
    "panko": "panko bread crumbs",
    "nonstick spray": "cooking spray",
    "non stick spray": "cooking spray",
}

# Keep in step with formatPaste in static/ingredients.js. Some recipe sites
# copy a whole checklist as a single line with a square between ingredients.
MARKERS = re.compile(r"[•▪▫●○◦‣☐☑☒□▢■◻◼⬜⬛✓✔✅🔲🔳]|\[[ \txX✓]*\]")
CONTROLS = re.compile(r"(?:\d+(?:x|×)\s*)+|us customary|metric|cook mode|scale", re.I)


def clean_lines(text):
    text = re.sub("[\u200b\u200c\u200d\ufeff\ufe0e\ufe0f]", "", text)
    for line in MARKERS.split(text):
        for part in line.splitlines():
            raw = re.sub(r"^(?:[\s*–—-]|\d+[.)]\s+)+", "", part).strip()
            if raw and not CONTROLS.fullmatch(raw):
                yield raw


def shopping_item(raw, query):
    item = {"raw": raw, "query": query.lower()}
    key = re.sub(r"[-‑–\s]+", " ", item["query"].replace("’", "").replace("'", ""))
    if re.fullmatch(r"(?:a )?neutral (?:flavou?red |tasting )?(?:cooking )?oil", key):
        key = "neutral oil"
    replacement = DEFAULTS.get(key)
    if replacement:
        item["query"] = replacement
        # Preserve the recipe wording for editing and show the actual shopping
        # term, with its original amount, on the checklist and offline copy.
        pattern = r"\s+".join(re.escape(word) for word in query.split())
        item["label"] = re.sub(pattern, replacement, raw, count=1, flags=re.I)
    return item


def parse_recipe(text):
    items = []
    lines = list(clean_lines(text))
    for index, line in enumerate(lines):
        if re.fullmatch(r"ingredients\s*:?", line, re.I):
            lines = lines[index + 1:]
            break
    for raw in lines:
        if re.match(r"^(instructions|directions|method|preparation|steps)\s*:?$", raw, re.I):
            break
        if not raw or raw.endswith(":") or raw.lower() == "ingredients":
            continue
        if len(raw) > 200:
            raise ValueError("Keep each ingredient under 201 characters, one per line.")
        query = re.sub(r"\([^)]*\)", " ", raw)
        query = re.split(r",|;|\s+(?:to taste|as needed|for garnish|for (?:deep )?frying|"
                         r"for cooking|for sautéing|for sauteing|plus more)\b", query, flags=re.I)[0]
        query = " ".join(query.split())
        if not re.match(r"^\d+(\.\d+)?%", query):
            query = PREFIX.sub("", query).strip()
        query = PREP.sub("", query).strip()
        query = re.sub(r"\s+cloves?$", "", query, flags=re.I) if "garlic" in query.lower() else query
        query = query or raw
        # Split this common recipe shorthand without merging other distinct items.
        parts = ["salt", "black pepper"] if query.lower() in ("salt and pepper", "salt & pepper") else [query]
        for part in parts:
            items.append(shopping_item(raw if len(parts) == 1 else part, part))
    if not 1 <= len(items) <= 40:
        raise ValueError("Enter between 1 and 40 ingredients, one per line.")
    return items


def tokens(text):
    return {re.sub(r"(?<=o)es$|(?<=[^s])s$", "", word)
            for word in re.findall(r"\w+", text.lower()) if word not in {"fresh", "of", "and"}}


def rank(query, products):
    """Keep the store's ranking within full and partial matches."""
    want = tokens(query)
    def score(item):
        words = tokens(item["name"])
        return len(want - words), words != want

    products = sorted(products, key=score)[:6]
    return products, bool(products and want and score(products[0])[0] == 0)
