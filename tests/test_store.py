import os

import pytest

from woodmans import lookup, product, search_url
from offline import thumbnail


def test_card():
    photo = "https://www.instacart.com/image-server/flour.png"
    card = product({"name": "Bread Flour", "image": photo,
                    "text": "Sale\n$199\nBread Flour\n5 lb\nAisle 13 - Shelf B19\nAdd"})
    assert card == dict(name="Bread Flour", size="5 lb", aisle="13", shelf="B19",
                  image=photo, department="", pack={"unit":"lb", "amount":5})


def test_sale_price_uses_current_label_and_preserves_original():
    card = product({"name":"Flour", "text":
        "Current price: $1.99\n$199\nOriginal Price: $2.19\n$2.19\n9% off\nFlour\n5 lb\nAdd"})
    assert card["price"] == dict(cents=199, originalCents=219, unit="package",
                                  estimated=False, pack=dict(unit="lb", amount=5))


def test_estimated_and_per_pound_prices():
    banana = product({"name":"Banana", "text":
        "Current price: $0.24 each (estimated)\n$024\nBanana\nSold individually\n"
        "$0.59 / lb\nAbout 0.4 lb each\nProduce\nAdd"})
    assert banana["price"] == dict(cents=24, unit="each", estimated=True, individual=True)
    chicken = product({"name":"Chicken", "text":"Current price: $3.99 per pound\n$399\nChicken\nMeat"})
    assert chicken["price"] == dict(cents=399, unit="lb", estimated=False)
    assert "price" not in product({"name":"Item", "text":"Original Price: $4.00\nItem\n$0.90 / lb"})


@pytest.mark.parametrize("line,expected", [
    ("Produce", ("", "", "Produce")),
    ("Aisle M - Shelf B08", ("M", "B08", "")),
    ("Aisle 5", ("5", "", "")),
    ("", ("", "", "")),
])
def test_other_locations(line, expected):
    card = product({"name": "Garlic", "text": "Garlic\n" + line + "\nAdd",
                    "image": "https://www.instacart.com.example.org/garlic"})
    assert not card["image"]
    assert (card["aisle"], card["shelf"], card["department"]) == expected


def test_url():
    assert search_url("mac & cheese").endswith("s?k=mac+%26+cheese")


@pytest.mark.skipif(not os.getenv("LIVE_STORE"), reason="Set LIVE_STORE=1 for live store access")
def test_live():
    store, flour, garlic = lookup("53704", ["all-purpose flour", "garlic", "garlic"])
    assert "Madison" in store["store"]
    assert any(p["aisle"] and p["shelf"] and p["image"] for p in flour["choices"])
    assert any(p.get("price", {}).get("cents") for p in flour["choices"])
    assert any(p["department"] == "Produce" for p in garlic["choices"])
    assert thumbnail(flour["choices"][0]["image"]).startswith("data:image/jpeg;base64,")
