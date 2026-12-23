"""Read the same guest in-store results a shopper sees on ShopWoodman's."""
import re
from urllib.parse import urlencode, urlparse

from playwright.sync_api import Error, TimeoutError, sync_playwright
from pricing import card_price, package_size

STORE = "https://shopwoodmans.com/store/woodmans-food-markets/"
IN_STORE = re.compile(r"^In-Store\b", re.I)


class LookupProblem(Exception):
    """An actionable message that can be shown to the shopper."""


def search_url(query):
    return STORE + "s?" + urlencode({"k": query})


def product(card):
    name = card["name"].strip()
    lines = [line.strip() for line in card["text"].splitlines() if line.strip()]
    # The lines following the product heading are optional size and location.
    tail = lines[lines.index(name) + 1:] if name in lines else []
    details = []
    for line in tail:
        if re.match(r"^(Add\b|Out of stock|Many in stock|Low stock|Save\b)", line, re.I):
            break
        details.append(line)
    aisle, shelf, department, size = "", "", "", ""
    for line in details:
        match = re.search(r"\bAisle\s*:?\s*([\w.]+)", line, re.I)
        slot = re.search(r"\bShelf\s*:?\s*([\w.-]+)", line, re.I)
        if match or slot:
            if match:
                aisle = match[1]
            if slot:
                shelf = slot[1]
        elif re.search(r"\d|^each$", line, re.I):
            size = line
        else:
            department = line
    photo = card.get("image", "")
    parsed = urlparse(photo)
    if parsed.scheme != "https" or parsed.hostname not in {
        "www.instacart.com", "shopwoodmans.com", "d2lnr5mha7bycj.cloudfront.net"
    }:
        photo = ""
    result = dict(name=name, size=size, image=photo, aisle=aisle, shelf=shelf,
                  department=department)
    if price := card_price(lines, size):
        result["price"] = price
    elif pack := package_size(size):
        result["pack"] = pack
    return result


def choose_store(page, zipcode):
    page.goto(STORE, wait_until="domcontentloaded", timeout=30000)
    page.get_by_role("textbox", name=re.compile("zip code", re.I)).fill(zipcode)
    page.get_by_role("button", name="Start Shopping").click()
    modal = page.get_by_role("dialog", name=re.compile("how would you like", re.I))
    address = page.get_by_text(re.compile("try adding a full address", re.I))
    try:
        modal.or_(address).first.wait_for(timeout=25000)
    except TimeoutError as exc:
        raise LookupProblem("Woodman’s didn’t offer a store. Check your ZIP code and try again.") from exc
    if address.is_visible():
        raise LookupProblem("Woodman’s needs more than this ZIP. Try the ZIP of a nearby store instead.")
    modal.get_by_role("button", name=IN_STORE).click()
    modal.get_by_role("button", name="Confirm", exact=True).click()
    modal.wait_for(state="hidden")
    return current_store(page)


def current_store(page):
    button = page.get_by_role("banner").get_by_role("button", name=IN_STORE)
    label = button.inner_text().strip().splitlines()[-1].strip()
    if not label or IN_STORE.match(label):
        raise LookupProblem("Couldn’t verify your Woodman’s store. Try your store’s ZIP code.")
    return label


def search(page, query, branch):
    field = page.get_by_role("textbox", name="Search", exact=True)
    field.fill(query)
    field.press("Enter")
    main = page.get_by_role("main")
    # Never use a previous search's results while the SPA changes screens.
    pattern = r'^Results for ["“]' + re.escape(query) + r'["”]$'
    heading = main.get_by_role("heading", level=1, name=re.compile(pattern, re.I))
    heading.wait_for(timeout=12000)
    cards = main.get_by_role("group").filter(has=page.locator("h3"))
    empty = main.get_by_text(re.compile(r"no results|couldn.t find|no items found|no matches", re.I))
    cards.first.or_(empty.first).first.wait_for(timeout=16000)
    if current_store(page) != branch:
        raise LookupProblem("Woodman’s changed the selected store. Check the ZIP and retry.")
    if empty.first.is_visible():
        return []
    data = cards.evaluate_all("""els => els.slice(0, 10).map(el => ({
        name: el.querySelector("h3").innerText,
        text: el.innerText,
        image: el.querySelector("img")?.src || ""
    }))""")
    return [product(card) for card in data if card["name"]
            and not re.search(r"\bout of stock\b", card["text"], re.I)]


def lookup(zipcode, queries, *, cached_store=None, cached_queries=()):
    """Yield verified store and product events in order, using an isolated session."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(locale="en-US")
            page.set_default_timeout(15000)
            branch = choose_store(page, zipcode)
            yield {"store": branch}
            # A ZIP can resolve to a different branch since the original build.
            if cached_store and branch != cached_store:
                queries = [*queries, *cached_queries]
            failures = 0
            for query in dict.fromkeys(queries):
                try:
                    choices = search(page, query, branch)
                except Error:
                    failures += 1
                    yield {"query": query, "problem": "Search unavailable"}
                    if failures >= 2:
                        raise LookupProblem("Repeated store search failures. Please retry later.")
                else:
                    failures = 0
                    yield {"query": query, "choices": choices}
        finally:
            browser.close()
