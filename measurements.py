"""Exact recipe arithmetic for shopping lists. Never infer weight from volume."""
from fractions import Fraction
import re
from typing import NamedTuple
import unicodedata


class Unit(NamedTuple):
    family: str
    scale: int
    singular: str
    plural: str


# Each family shares one base unit. Package counts only combine with like counts.
UNITS = {}


def register(family, scale, singular, plural, *aliases):
    unit = Unit(family, scale, singular, plural)
    for name in (singular, plural, *aliases):
        UNITS[name] = unit


register("volume", 1, "tsp", "tsp", "teaspoon", "teaspoons", "tsps")
register("volume", 3, "tbsp", "tbsp", "tablespoon", "tablespoons", "tbs", "tbsps", "tbl", "tbls", "tblsp", "tblsps")
register("volume", 6, "fl oz", "fl oz", "fl. oz", "floz", "fluid ounce", "fluid ounces")
register("volume", 48, "cup", "cups", "c")
register("volume", 96, "pint", "pints", "pt", "pts")
register("volume", 192, "quart", "quarts", "qt", "qts")
register("volume", 768, "gallon", "gallons", "gal")
register("metric volume", 1, "ml", "ml", "milliliter", "milliliters", "millilitre", "millilitres")
register("metric volume", 1000, "l", "l", "liter", "liters", "litre", "litres")
register("weight", 1, "oz", "oz", "ounce", "ounces")
register("weight", 16, "lb", "lb", "lbs", "pound", "pounds")
register("metric weight", 1, "g", "g", "gram", "grams")
register("metric weight", 1000, "kg", "kg", "kilogram", "kilograms")
for noun in ("can", "jar", "bag", "packet", "handful", "stick", "slice", "head", "sprig", "stalk", "clove"):
    register(noun, 1, noun, noun + "s")
for noun in ("pinch", "dash", "box", "bunch"):
    register(noun, 1, noun, noun + "es")
register("package", 1, "package", "packages", "pkg")
COUNT = Unit("count", 1, "", "")
GRAMS_PER_LB = Fraction("453.59237")
ML_PER_TSP = Fraction("4.92892159375")

FRACTIONS = "¼½¾⅐⅑⅒⅓⅔⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞"
NOTE = re.compile(r"\((?:[^()]|\([^()]*\))*\)")
NUMBER = rf"(?:\d+\s*/\s*\d+|(?:\d*\.\d+|\d+)(?:[ -]\d+/\d+| *[{FRACTIONS}])?|[{FRACTIONS}])"
AMOUNT = rf"{NUMBER}(?:\s*(?:[-–—]|to|or)\s*{NUMBER})?"
UNIT = r"(?:" + "|".join(map(re.escape, UNITS)) + r")\b\.?"
PREFIX = re.compile(
    rf"^(?P<about>about\s+)?(?P<amount>{AMOUNT}|an?\b)\s*"
    rf"(?:-?(?P<unit>{UNIT})\s*)?(?:-?(?P<second>{UNIT})\s*)?(?:of\s+)?", re.I)


def quantity(value):
    if value in ("a", "an"):
        return Fraction(1)
    if value[-1] in FRACTIONS:
        glyph = unicodedata.normalize("NFKC", value[-1]).replace("⁄", "/")
        value = value[:-1] + " " + glyph
    value = re.sub(r"\s*/\s*", "/", value)
    return sum(Fraction(part) for part in value.replace("-", " ").split())


def format_amount(value):
    whole, remainder = divmod(value, 1)
    if not remainder:
        return str(whole)
    return f"{whole} {remainder}" if whole else str(remainder)


# Only combine known singular/plural pairs. A loose product or token match can
# mistakenly collapse ingredients such as eggs and egg whites.
PLURALS = {
    name: name + "s" for name in (
        "egg", "egg white", "egg yolk", "onion", "green onion", "carrot", "lemon",
        "lime", "apple", "banana", "bell pepper", "chicken breast", "mushroom",
    )
}
PLURALS.update({"tomato": "tomatoes", "potato": "potatoes"})


def uncertain_amount(raw):
    if re.search(r"\b(?:optional|plus)\b|\+", raw, re.I):
        return True
    for note in NOTE.finditer(raw):
        # Leave package sizes alone. A cooking note can mention other
        # quantities, e.g. "mixed with 1 tbsp water" or "1 tbsp for spicy".
        body = note[0][1:-1].strip()
        if re.match(rf"(?:{NUMBER}|about\b)", body, re.I) and not re.search(r"\bfor\b", body, re.I):
            return True
    return False


def dimension(unit):
    return unit.family.removeprefix("metric ")


def in_metric(unit, amount):
    """Use exact US customary conversions within a dimension."""
    value = amount * unit.scale
    if unit.family == "weight":
        return value * GRAMS_PER_LB / 16
    if unit.family == "volume":
        return value * ML_PER_TSP
    return value


def equivalent(note, name):
    """Accept only a complete equivalent measure, never a mixing instruction."""
    match = PREFIX.fullmatch(note)
    if match and match["unit"] and not match["second"] and not match["about"]:
        unit = UNITS[match["unit"].rstrip(".")]
        if dimension(unit) not in ("weight", "volume"):
            return None
        number = match["amount"]
    else:
        # "350g eggs (7 large eggs)" supplies a count for an egg carton.
        match = re.fullmatch(r"(\d+)\s+(?:(?:small|medium|large|extra large)\s+)?(.+)", note)
        if not match or PLURALS.get(match[2], match[2]) != PLURALS.get(name, name):
            return None
        number, unit = match[1], COUNT
    if not re.fullmatch(NUMBER, number):
        return None
    try:
        amount = quantity(number)
    except (ValueError, ZeroDivisionError):
        return None
    return (unit, amount) if amount > 0 else None


def measurements(item):
    """Return one amount per dimension. Alternatives describe the same food."""
    raw = " ".join(item["raw"].lower().split())
    alternate = None
    prefix = PREFIX.match(raw)
    primary = UNITS.get(prefix["unit"].rstrip(".")) if prefix and prefix["unit"] else None
    if primary and dimension(primary) in ("weight", "volume"):
        for note in NOTE.finditer(raw):
            alternate = equivalent(note[0][1:-1].strip(), item["query"])
            if alternate:
                raw = raw[:note.start()] + " " + raw[note.end():]
                break
    if uncertain_amount(raw):
        return None
    raw = NOTE.sub(" ", raw).strip()
    match = PREFIX.match(raw)
    if not match or match["about"] or match["second"]:
        return None
    if not re.fullmatch(rf"{NUMBER}|an?", match["amount"]):
        return None
    # Do not add percentages, sized packs, optional extras or compound amounts.
    rest = raw[match.end():]
    if not rest or rest.startswith(("%", "-", "/")) or re.search(r"[()]", raw):
        return None
    try:
        amount = quantity(match["amount"])
    except (ValueError, ZeroDivisionError):
        return None
    unit = UNITS.get((match["unit"] or "").rstrip("."), COUNT)
    if unit == COUNT and re.match(r"garlic cloves?\b", rest):
        unit = UNITS["clove"]
    name = re.sub(r"^all[ ‑–]purpose flour$", "all-purpose flour", item["query"])
    if unit == COUNT:
        size = re.match(r"(small|medium|large)\s+", rest)
        name = (size[0] if size else "") + PLURALS.get(name, name)
    amounts = {dimension(unit): (unit, amount)}
    if alternate:
        amounts.setdefault(dimension(alternate[0]), alternate)
    return name, amounts


def combined_amount(entries):
    units = sorted({unit for unit, _ in entries}, key=lambda u: -u.scale)
    if len({unit.family for unit in units}) > 1:
        total = sum(in_metric(unit, amount) for unit, amount in entries)
        for unit in units:
            value = total / in_metric(unit, 1)
            if value.denominator <= 8:
                label = unit.singular if value <= 1 else unit.plural
                return f"{format_amount(value)} {label}"
        unit = UNITS["g" if dimension(units[0]) == "weight" else "ml"]
        # Mixed systems can give long decimals. Keep the editor readable.
        return f"{float(total):.3f}".rstrip("0").rstrip(".") + " " + unit.singular
    total = sum(amount * unit.scale for unit, amount in entries)
    # Prefer the largest recipe unit that gives a familiar kitchen fraction.
    unit = next((u for u in units if (total / u.scale).denominator <= 8), units[-1])
    if unit == UNITS["tbsp"] and (total / unit.scale).denominator % 3 == 0:
        unit = UNITS["tsp"]
    value = total / unit.scale
    label = unit.singular if value <= 1 else unit.plural
    return (format_amount(value) + " " + label).strip()


def combine_items(items):
    """Keep first occurrence order and preserve original lines for review."""
    groups = []
    result = []
    for item in items:
        measured = measurements(item)
        if measured is None:
            result.append(item)
            continue
        name, amounts = measured
        # Only add a measure if every line in the group supplies it.
        for other, _, shared, entries in groups:
            if name == other and shared.intersection(amounts):
                shared.intersection_update(amounts)
                entries.append((item, amounts))
                break
        else:
            groups.append((name, len(result), set(amounts), [(item, amounts)]))
            result.append(item)

    for name, index, shared, entries in groups:
        if len(entries) == 1:
            continue
        amounts = [combined_amount([measures[key] for _, measures in entries])
                   for key in entries[0][1] if key in shared]
        combined = f"{amounts[0]} {name}"
        if len(amounts) == 2:
            suffix = " " + name if "count" in shared else ""
            combined += f" ({amounts[1]}{suffix})"
        result[index] = {"raw": combined, "query": result[index]["query"],
                         "sources": [item["raw"] for item, _ in entries]}
    # An unmeasured garnish is a reminder to use the same ingredient.
    # Only attach it when there is exactly one measured row it could mean.
    garnishes = []
    for item in result:
        note = re.search(r"\bfor (sprinkling|dusting)$", item["raw"], re.I)
        if not note or PREFIX.match(item["raw"]):
            continue
        matches = [result[index] for _, index, _, _ in groups if result[index]["query"] == item["query"]]
        if len(matches) == 1:
            target = matches[0]
            target.setdefault("sources", [target["raw"]]).append(item["raw"])
            target["raw"] += f" (extra for {note[1].lower()})"
            if "label" in target:
                target["label"] += f" (extra for {note[1].lower()})"
            garnishes.append(item)
    return [item for item in result if item not in garnishes]
