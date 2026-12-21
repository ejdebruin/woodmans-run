# Woodman’s Run

Paste recipe ingredients, enter a five-digit ZIP, and build a mobile shopping list from [ShopWoodman’s](https://shopwoodmans.com/store/woodmans-food-markets/). The app shows the selected branch, original recipe quantities, suggested products, photos, and locations. This independent planner uses guest in-store search. It never signs in to ShopWoodman’s, modifies a cart, or places an order.

## Run on Windows

With the environment already installed in this checkout, run the following in PowerShell from the repository root.

```powershell
.\.venv\Scripts\python.exe app.py
```

Open [localhost on port 8000](http://localhost:8000/). Stop the server with Ctrl+C. If the server is already running, open the link directly.

For a fresh checkout, use Python 3.12 and run these steps once before starting the server.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m playwright install chromium
```

On macOS or Linux, create the environment with `python3 -m venv .venv`, then use `.venv/bin/python` for the install and launch commands. On Linux, Playwright may need system libraries via `python -m playwright install --with-deps chromium` in the virtual environment.

## Make a list

1. Select **Try a sample** or paste one ingredient per line, up to 40 ingredients. Include quantities and units. For best results, omit instructions and put section headings on their own lines ending in a colon.
2. Enter your ZIP and optionally name the list. Select **Build shopping list**. Woodman’s chooses its default in-store branch for the ZIP. Verify the store shown above the list. If the site asks for a full address or selects another branch, try the store’s own ZIP.
3. Check product names and package sizes. Use **Change** to pick another product or **Review** for uncertain results. A switch updates the photo and location. Some products only show a department such as Produce or Dairy. Missing locations stay blank or are labeled unavailable.
4. Shop in aisle order or select **Recipe order**. Check off products as you go. **Edit ingredients** lets you rebuild a separate list. **My lists** reopens a saved list, including the selected products and checks.

Matching is a suggestion based on the product title and store ranking. Recipe amounts do not determine the number of packages. The app does not validate dietary restrictions, inventory, or current placement. Saved lists keep their original results until you rebuild.

## Use on a phone

- **Without a server connection at the store**, choose **Save offline** while connected. Open the downloaded `woodmans-list.html` in a browser on your phone. It includes the current checks, product labels, locations and any thumbnails the server could embed. New checks in this copy last while the file stays open and do not sync. **Print** also works for paper or PDF.
- **For a list shared between your computer and phone**, create a Woodman’s Run account before building the list. Use a separate password. Sign in to the same app server on your phone, then select **My lists**. Reopening My lists refreshes the account data. Concurrent changes to a list use the last saved version. Guest lists stay in that browser on that exact origin, and are not imported when you sign in.
- **To run on a trusted private LAN**, stop the local-only server and bind to the computer’s private IPv4 address. In PowerShell, run `ipconfig` to find it. Replace the example below with your address. On the same Wi-Fi, open `http://192.168.1.42:8000/` using that address. The computer needs to stay awake for online features. Use the offline export before leaving Wi-Fi.

```powershell
$env:HOST = "192.168.1.42"
.\.venv\Scripts\python.exe app.py
```

The default host is `127.0.0.1` and the default `PORT` is `8000`. Plain HTTP is unencrypted. Use HTTPS for accounts across a network. Keep this personal app off the public internet. It has open registration, no password recovery or login throttling, and no public deployment configuration. Behind an HTTPS reverse proxy, set `HTTPS_ONLY=1` for secure session cookies and disable response buffering for the build endpoint.

## Implementation plan and data flow

1. **Parse** in `ingredients.py`. Preserve the recipe text and remove common quantities, units, and preparation notes from search terms.
2. **Find the store and search** in `woodmans.py`. Playwright opens an isolated Chromium session per list, submits the ZIP, selects In-Store and checks the branch before reading visible result cards. Search once per distinct term, sequentially. Stop on a store change or repeated search failures. The storefront can change, so keep its selectors and product parsing here.
3. **Build and save** in `app.py`. Flask streams newline-delimited JSON through Waitress with up to two active builds. Rank up to ten product cards and offer up to six options. The browser shows progress and keeps uncertain items for review. A successful build remembers the ZIP. Accounts store password hashes, ZIPs and lists in `instance/lists.sqlite3`. The session signing key is in `instance/session.key`. Keep both private and out of Git.
4. **Shop and export** in `templates/`, `static/` and `offline.py`. Online photos load from the product source. The offline exporter accepts only the expected Instacart thumbnail path and embeds small JPEGs when available. The illustration is original generated artwork. The locally bundled Fraunces and DM Sans fonts include their licenses in `static/`.

The Python server receives the recipe. ShopWoodman’s receives the ZIP and search terms. Guest lists use local browser storage. Store lookup requires internet and works only where the site offers a ZIP-based in-store selection. Review retailer terms and permissions before scaling beyond personal use.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pip install pytest
.\.venv\Scripts\python.exe -m pytest -q
```

The default suite uses isolated temporary databases and skips live access. To include a real Madison ZIP lookup, flour and garlic searches, and a thumbnail check, run the following.

```powershell
$env:LIVE_STORE = "1"
.\.venv\Scripts\python.exe -m pytest -q
Remove-Item Env:LIVE_STORE
```
