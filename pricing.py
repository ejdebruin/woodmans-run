"""Read ShopWoodman's price labels and describe quantities in comparable units."""
from fractions import Fraction
import re

from measurements import NUMBER, UNIT, UNITS, measurement, quantity


# The visual price on the same card can lose the decimal point ("$199").
# Prefer the labeled price and never interpret that compact text as dollars.
PRICE = re.compile(
    r"(current|original) price:\s*\$(\d{1,5})\.(\d\d)"
    r"(?:\s+(each|per package|per pound|/lb))?(\s*\(estimated\))?", re.I)
SIZE = re.compile(rf"({NUMBER})\s*({UNIT}|ct|count|gal)", re.I)


def normalized(unit, amount):
    if unit.family == "weight":
        return "lb", amount * unit.scale / 16
    if unit.family == "metric weight":
        return "lb", amount * unit.scale / Fraction("453.59237")
    return unit.family, amount * unit.scale


def purchase_need(item):
    measured = measurement(item)
    if not measured:
        return None
    _, unit, amount = measured
    family, value = normalized(unit, amount)
    if family in ("lb", "volume", "metric volume", "count", "package") and 0 < value <= 1000000:
        return {"unit": family, "amount": float(value)}
    return None


def package_size(size):
    match = SIZE.fullmatch(size.lower())
    if not match:
        return None
    try:
        amount = quantity(match[1])
    except (ValueError, ZeroDivisionError):
        return None
    unit = match[2].rstrip(".")
    if unit in ("ct", "count"):
        family, value = "count", amount
    else:
        family, value = normalized(UNITS["gallon" if unit == "gal" else unit], amount)
    if 0 < value <= 1000000:
        return {"unit": family, "amount": float(value)}
    return None


def card_price(lines, size):
    prices = {}
    for line in lines:
        match = PRICE.fullmatch(line)
        if match:
            kind, dollars, cents, basis, estimate = match.groups()
            prices[kind.lower()] = (int(dollars) * 100 + int(cents),
                                    (basis or "").lower(), bool(estimate))
    if "current" not in prices:
        return None
    cents, basis, estimated = prices["current"]
    unit = {"per pound": "lb", "/lb": "lb", "each": "each"}.get(basis, "package")
    price = {"cents": cents, "unit": unit, "estimated": estimated}
    if "original" in prices:
        original, old_basis, _ = prices["original"]
        if original > cents and old_basis == basis:
            price["originalCents"] = original
    if unit == "package" and (pack := package_size(size)):
        price["pack"] = pack
    if unit == "each" and any(s.lower() == "sold individually" for s in lines):
        price["individual"] = True
    return price


def valid_price(price):
    if not isinstance(price, dict) or price.get("unit") not in ("lb", "each", "package"):
        return False
    if not all(type(value) is int and 0 <= value <= 9999999
               for value in (price.get("cents"), price.get("originalCents", 0))):
        return False
    return all(isinstance(price.get(key, False), bool) for key in ("individual", "estimated"))


def valid_purchase(item, amount):
    # Store thousandths so per-pound purchases and shared edits use exact integers.
    index = item.get("index", -1)
    choices = item.get("choices", [])
    if type(amount) is not int or not 1 <= amount <= 999000 or not 0 <= index < len(choices):
        return False
    price = choices[index].get("price")
    return valid_price(price) and (price["unit"] == "lb" or amount % 1000 == 0)
