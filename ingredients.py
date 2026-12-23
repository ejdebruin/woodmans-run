"""Conservative, line-oriented parsing. Always keep the original for shopping."""
import re

from measurements import NOTE, PREFIX, UNITS, combine_items, measurements, quantity, uncertain_amount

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
    "evoo": "extra virgin olive oil",
    "heavy cream": "heavy whipping cream",
    "caster sugar": "superfine sugar",
    "castor sugar": "superfine sugar",
    "bicarb soda": "baking soda",
    # The spice aisle often labels dried herbs by the form in the jar.
    "dried oregano": "oregano leaves",
    "dried oregano leaves": "oregano leaves",
    "dried basil": "basil leaves",
    "dried basil leaves": "basil leaves",
    "dried thyme": "thyme leaves",
    "dried thyme leaves": "thyme leaves",
    "dried rosemary": "rosemary leaves",
    "dried rosemary leaves": "rosemary leaves",
    "dried parsley": "parsley flakes",
    "dried parsley flakes": "parsley flakes",
    "dried dill": "dill weed",
    "dried dill weed": "dill weed",
    "dried bay leaves": "bay leaves",
    "red pepper flakes": "crushed red pepper flakes",
    "red chili flakes": "crushed red pepper flakes",
    "red chilli flakes": "crushed red pepper flakes",
    "red chili pepper flakes": "crushed red pepper flakes",
    "red chilli pepper flakes": "crushed red pepper flakes",
    "crushed red chili flakes": "crushed red pepper flakes",
    "crushed red chilli flakes": "crushed red pepper flakes",
    "chili flakes": "crushed red pepper flakes",
    "chilli flakes": "crushed red pepper flakes",
    "crushed red pepper": "crushed red pepper flakes",
    # Recipe names and common US grocery names.
    "sun dried tomatoes": "sun dried tomatoes",
    "sundried tomatoes": "sun dried tomatoes",
    "sun dried tomatoes packed in oil": "sun dried tomatoes in oil",
    "spring onion": "green onion",
    "spring onions": "green onions",
    "fresh coriander": "cilantro",
    "coriander leaves": "cilantro",
    "fresh coriander leaves": "cilantro",
    "courgette": "zucchini",
    "courgettes": "zucchini",
    "aubergine": "eggplant",
    "aubergines": "eggplant",
    "rocket": "arugula",
    "rocket leaves": "arugula",
    "chicken breast halves": "chicken breast",
    "boneless chicken breast halves": "boneless chicken breast",
    "skinless chicken breast halves": "skinless chicken breast",
    "boneless skinless chicken breast halves": "boneless skinless chicken breast",
    "skinless boneless chicken breast halves": "boneless skinless chicken breast",
    "skinless boneless chicken breast": "boneless skinless chicken breast",
    "skinless boneless chicken breasts": "boneless skinless chicken breasts",
    "skinless boneless chicken thighs": "boneless skinless chicken thighs",
}

# Prefer a complete known name over a shorter substring. Only discard a
# recognized preparation tail, never unknown qualifiers like "gluten-free".
NAMES = set(DEFAULTS) | set(DEFAULTS.values()) | {
    "chicken", "chicken breast", "chicken breasts", "chicken thighs",
    "boneless skinless chicken breast", "boneless skinless chicken breasts",
    "boneless skinless chicken thighs", "chicken stock", "chicken broth",
    "pineapple", "pineapple chunks", "pineapple juice", "fresh pineapple chunks",
    "bell pepper", "red bell pepper", "green bell pepper", "red onion", "onion",
    "garlic", "ginger", "fresh ginger", "cornstarch", "soy sauce", "mirin",
    "chili garlic sauce", "white pepper", "olive oil", "extra virgin olive oil",
    "butter", "unsalted butter", "eggs", "milk", "whole milk", "water", "salt",
}
KNOWN_NAME = re.compile(
    r"^(?:" + "|".join(map(re.escape, sorted(NAMES, key=len, reverse=True))) +
    r")(?=$|\s+(?:(?:finely|roughly|thinly|freshly)\s+)?"
    r"(?:cut into|chopped|sliced|diced|minced|grated|drained|divided|melted|softened|peeled)\b)", re.I)
MODIFIER = re.compile(r"^(fresh|frozen|canned|dried|red|green|yellow|orange|white|black|"
                      r"small|medium|large|salted|unsalted|boneless|bone-in|skinless)\b", re.I)
LINK = re.compile(r"\[([^\]\n]+)\]\((?:[^()\n]|\([^()\n]*\))*\)")
# Match the entire search term so coconut water and water chestnuts stay.
COOKING_WATER = re.compile(
    r"(?:(?:plain|tap|warm|lukewarm|hot|cold|boiling|boiled|ice|ice[- ]cold|"
    r"room[- ]temperature|fresh|filtered|very|slightly)\s+)*water(?: at room temperature)?")


def preferred_name(query):
    # "fresh or canned fruit" shares a noun. "chicken or tofu" does not.
    first, *others = re.split(r"\s+or\s+", query, flags=re.I)
    if others and MODIFIER.fullmatch(first):
        last = MODIFIER.match(others[-1])
        if last and others[-1][last.end():].strip():
            first += others[-1][last.end():]
        else:
            return query
    first = PREP.sub("", first).strip()
    if match := KNOWN_NAME.match(first):
        return match[0]
    return first


# Keep in step with formatPaste in static/ingredients.js. Some recipe sites
# copy a whole checklist as a single line with a square between ingredients.
MARKERS = re.compile(r"[•▪▫●○◦‣☐☑☒□▢■◻◼⬜⬛✓✔✅🔲🔳]|\[[ \txX✓]*\]")
CONTROLS = re.compile(r"(?:\d+(?:x|×)\s*)+|us customary|metric|cook mode|scale", re.I)


def clean_lines(text):
    text = re.sub("[\u200b\u200c\u200d\ufeff\ufe0e\ufe0f]", "", text)
    text = LINK.sub(r"\1", text)
    for line in MARKERS.split(text):
        for part in line.splitlines():
            raw = re.sub(r"^(?:[\s*–—-]|\d+[.)]\s+)+", "", part).strip()
            if re.match(r"^#{1,6}\s", raw):
                raw = raw.lstrip("# ").strip()
                if not re.fullmatch(r"(ingredients|instructions|directions|method|preparation|steps):?", raw, re.I):
                    continue
            if raw and not CONTROLS.fullmatch(raw):
                yield raw


def shopping_item(raw, query):
    item = {"raw": raw, "query": query.lower()}
    key = re.sub(r"[-‑–\s]+", " ", item["query"].replace("’", "").replace("'", ""))
    if re.fullmatch(r"(?:a )?neutral (?:flavou?red |tasting )?(?:cooking )?oil", key):
        key = "neutral oil"
    replacement = DEFAULTS.get(key)
    if replacement and replacement != item["query"]:
        item["query"] = replacement
        # Preserve the recipe wording for editing and show the actual shopping
        # term, with its original amount, on the checklist and offline copy.
        pattern = r"\s+".join(re.escape(word) for word in query.split())
        item["label"] = re.sub(pattern, replacement, raw, count=1, flags=re.I)
    return item


def cleaned_line(item):
    """Make a shopping line that the editor can feed back to the same parser."""
    raw, name = item["raw"], item["query"]
    if uncertain_amount(raw):
        # Keep both measures in an editable preview. Leave optional and
        # otherwise ambiguous lines exactly as the shopper pasted them.
        return item.get("label", raw) if measurements(item) else raw
    if re.search(r"\(extra for (sprinkling|dusting)\)$", raw):
        return raw
    match = PREFIX.match(raw)
    if not match or re.match(r"^\d+(?:\.\d+)?%", raw):
        return name
    # Keep package weights, options and compound measurements intact.
    if match["second"] or not raw[match.end():].strip():
        return raw
    amount = (match["about"] or "") + match["amount"]
    unit = UNITS.get((match["unit"] or "").lower().rstrip("."))
    if unit:
        try:
            singular = quantity(match["amount"].lower()) <= 1
        except (ValueError, ZeroDivisionError):
            return raw
        measure = unit.singular if singular else unit.plural
        return f"{amount} {measure} {name}"
    rest = raw[match.end():]
    if re.match(r"garlic cloves?\b", rest, re.I):
        return raw
    size = re.match(r"(large|medium|small)\s+", rest, re.I)
    return f"{amount} {size[0] if size else ''}{name}"


def parse_recipe(text, *, merge=True, cleanup=False):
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
        query = NOTE.sub(" ", raw)
        query = re.sub(r"\b(boneless|skinless),\s*(?=boneless\b|skinless\b)", r"\1 ", query, flags=re.I)
        query = re.split(r",|;|\s+(?:to taste|as needed|for|plus more)\b", query, flags=re.I)[0]
        query = " ".join(query.split())
        if not re.match(r"^\d+(\.\d+)?%", query):
            query = PREFIX.sub("", query).strip()
        query = preferred_name(query)
        query = re.sub(r"\s+cloves?$", "", query, flags=re.I) if "garlic" in query.lower() else query
        query = query or raw
        # Split this common recipe shorthand without merging other distinct items.
        parts = ["salt", "black pepper"] if query.lower() in ("salt and pepper", "salt & pepper") else [query]
        for part in parts:
            items.append(shopping_item(raw if len(parts) == 1 else part, part))
    if not 1 <= len(items) <= 40:
        raise ValueError("Enter between 1 and 40 ingredients, one per line.")
    if cleanup:
        items = [item for item in items if not COOKING_WATER.fullmatch(item["query"])]
    return combine_items(items) if merge else items


def tokens(text):
    text = re.sub(r"\bsundried\b", "sun dried", text.lower())
    return {re.sub(r"(?<=o)es$|(?<=[^s])s$", "", word)
            for word in re.findall(r"\w+", text) if word not in {"fresh", "of", "and"}}


def rank(query, products):
    """Keep the store's ranking within full and partial matches."""
    want = tokens(query)
    def score(item):
        words = tokens(item["name"])
        # Spice jars often end at "Crushed Red Pepper". Keep the other
        # words mandatory so ground pepper and fresh peppers don't qualify.
        if query == "crushed red pepper flakes" and re.search(
                r"\bcrushed red pepper$", item["name"], re.I):
            words.add("flake")
        return len(want - words), words != want

    products = sorted(products, key=score)[:6]
    return products, bool(products and want and score(products[0])[0] == 0)
