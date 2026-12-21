import os

import pytest

from woodmans import lookup, product, search_url
from offline import thumbnail


def test_card():
    photo = "https://www.instacart.com/image-server/flour.png"
    card = product({"name": "Bread Flour", "image": photo,
                    "text": "Sale\n$199\nBread Flour\n5 lb\nAisle 13 - Shelf B19\nAdd"})
    assert card == dict(name="Bread Flour", size="5 lb", aisle="13", shelf="B19",
                        image=photo, department="")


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
    assert any(p["department"] == "Produce" for p in garlic["choices"])
    assert thumbnail(flour["choices"][0]["image"]).startswith("data:image/jpeg;base64,")
