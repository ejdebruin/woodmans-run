"""Conservative, line-oriented parsing. Always keep the original for shopping."""
import re

FRACTIONS = "¼½¾⅐⅑⅒⅓⅔⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞"
NUMBER = rf"(?:\d+\s*/\s*\d+|(?:\d*\.\d+|\d+)(?:[ -]\d+/\d+| *[{FRACTIONS}])?|[{FRACTIONS}])"
AMOUNT = rf"{NUMBER}(?:\s*(?:[-–—]|to)\s*{NUMBER})?"
UNIT = (r"(?:cups?|c|tbsp?s?|tablespoons?|tsps?|teaspoons?|fl\.? oz|ounces?|oz|pounds?|lbs?|"
        r"kilograms?|kg|grams?|g|ml|milliliters?|liters?|l|quarts?|pints?|gallons?|"
        r"pinch(?:es)?|dash(?:es)?|cans?|jars?|bags?|boxes|box|packages?|packets?|pkg|"
        r"bunch(?:es)?|handfuls?|sticks?|slices?|heads?|sprigs?|stalks?|cloves?)\b\.?")
PREFIX = re.compile(rf"^(?:about\s+)?(?:{AMOUNT}|an?\b)\s*(?:[- ]?{UNIT}\s*){{0,2}}(?:of\s+)?", re.I)
PREP = re.compile(r"^(?:(?:finely|coarsely|roughly|thinly|freshly|chopped|grated|peeled|"
                  r"sliced|softened|melted|divided|large|small|medium|ripe|packed|sifted)\s+)+", re.I)


def parse_recipe(text):
    items = []
    if re.search(r"(?im)^\s*ingredients\s*:?\s*$", text):
        text = re.split(r"(?im)^\s*ingredients\s*:?\s*$", text, maxsplit=1)[1]
    for line in text.splitlines():
        raw = re.sub(r"^[\s•*▪●\-–—☐]+|^\s*\d+[.)]\s+", "", line).strip()
        if re.match(r"^(instructions|directions|method|preparation|steps)\s*:?$", raw, re.I):
            break
        if not raw or raw.endswith(":") or raw.lower() == "ingredients":
            continue
        if len(raw) > 200:
            raise ValueError("Keep each ingredient under 201 characters, one per line.")
        query = re.sub(r"\([^)]*\)", " ", raw)
        query = re.split(r",|;|\s+(?:to taste|as needed|for garnish|plus more)\b", query, flags=re.I)[0]
        query = " ".join(query.split())
        if not re.match(r"^\d+(\.\d+)?%", query):
            query = PREFIX.sub("", query).strip()
        query = PREP.sub("", query).strip()
        query = re.sub(r"\s+cloves?$", "", query, flags=re.I) if "garlic" in query.lower() else query
        query = query or raw
        # Split this common recipe shorthand without merging other distinct items.
        parts = ["salt", "pepper"] if query.lower() in ("salt and pepper", "salt & pepper") else [query]
        for part in parts:
            items.append({"raw": raw if len(parts) == 1 else part, "query": part.lower()})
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
