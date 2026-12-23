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

1. Choose **Find a recipe** to search by dish name and fill the list, select **Try a sample**, or paste up to 40 ingredients. One ingredient per line works best. A single comma-separated list also works for simple items. On Wi-Fi, if the Paste button cannot access the clipboard, touch and hold inside the box and choose **Paste**.
2. Enter your ZIP and optionally name the list. Select **Build shopping list**. Woodman’s chooses its default in-store branch for the ZIP. Verify the store shown above the list. If the site asks for a full address or selects another branch, try the store’s own ZIP.
3. Check product names and package sizes. Use **Change** to pick another product or **Review** for uncertain results. A switch updates the photo and location. Some products only show a department such as Produce or Dairy. Missing locations stay blank or are labeled unavailable.
4. Shop in aisle order or select **Recipe order**. Check off products as you go. **Edit ingredients** lets you rebuild a separate list. **My lists** reopens a saved list, including the selected products and checks.

### Repeated ingredients

New lists combine matching amounts by default. For example, 2 cups flour for the batter and 1 cup all-purpose flour for the topping become **3 cups all-purpose flour**. Select **Change** on a combined item to see the original lines. The editor keeps the full recipe.

Select your account name → **Settings** → **Merge repeated ingredients** to turn this on or off. The switch saves automatically across devices. Guest lists use the default. Saved lists stay unchanged. To apply your current setting to an old list, open it and select **Edit ingredients** and then **Build shopping list**.

The app combines US and metric weights or volumes, including fractions and decimals. It uses equivalents written in the recipe when a product is sold in different units. For example, 300 g heavy cream (1¼ cups) and 960 g heavy cream (4 cups) become **1260 g heavy whipping cream (5¼ cups)**. A one-quart carton holds four cups, so the list recommends two cartons. The app never assumes a fixed weight for a cup of food.

Different ingredients, ranges and incompatible measures stay separate. A matching unmeasured line marked “for sprinkling” or “for dusting” is saved as a note on the measured ingredient when there is only one match. It adds no extra quantity.

### Entering ingredients

Start an ingredient name to open a dropdown at the current line. Bold text shows the suggested additions. Tap a row or use the arrow keys and Enter. Escape closes the dropdown. Enter without a highlighted row starts a new line. When you paste a recipe, spelling suggestions show the original word crossed out. You choose which fixes to apply. The app keeps the amounts and allows free text.

Autocomplete uses locally bundled, generated ingredient thumbnails for common foods. The shopping list uses the selected product photos from the store.

Pasting removes checkboxes, bullets, section headings and serving scale controls. Markdown links keep their ingredient names. Choose **Clean up ingredients** under the lined paper to preview shopping quantities and names. This runs on your app server without AI or store searches. Use **Undo cleanup** before editing to restore the text. Building directly from the preview keeps the original lines and notes for **Edit ingredients**. If you change the preview, your edited text becomes the recipe.

Cleanup and store searches both prefer the first alternative. For example, “fresh or canned pineapple chunks” becomes “fresh pineapple chunks”. Check alternatives before building. Cleanup skips plain cooking water but keeps products like sparkling water, coconut water and water chestnuts. Quantities mentioned in preparation notes, such as water for mixing, are not added as separate ingredients.

The app converts generic terms to shopping defaults. For example, “neutral oil” becomes “vegetable oil”, “flour” becomes “all-purpose flour”, and “sugar” becomes “granulated sugar”. Specific choices like avocado oil and brown sugar stay unchanged. The mappings live in `ingredients.py`.

Cleanup also translates recipe wording into common grocery names. For example, “skinless boneless chicken breast halves” becomes “boneless skinless chicken breast” and “dried oregano” becomes “oregano leaves”. The app recognizes spice jars labeled “Crushed Red Pepper” when you ask for red pepper flakes.

The server caches ingredient names from [TheMealDB](https://www.themealdb.com/api.php) for its lifetime. A small built-in pantry works if the catalog is unavailable. Suggestions run in your browser. Only recipe searches send the dish name to TheMealDB. The integration uses the development key by default. For deployment, review [the service terms](https://www.themealdb.com/terms_of_use.php) and configure `MEALDB_KEY` on the server.

Matching is a suggestion based on the product title and store ranking. The app does not validate dietary restrictions, inventory, or current placement.

### Edit a list

**Edit ingredients** builds a separate list. For the same ZIP, the app reuses saved products, alternatives, locations and prices when the search term stays the same. Unchanged rows keep their checkmarks and purchase quantities. Changing an amount recalculates the estimate and clears that row’s checkmark and quantity override.

Removing or reordering items can skip Woodman’s entirely. New search terms and failed searches require a lookup. If the ZIP changes or Woodman’s returns a different store during a lookup, the app searches the whole list again. Select **Refresh all products and prices** when editing to start a fresh lookup for every item.

### Price estimates

Each new search saves the displayed price with each product option, including alternatives in **Change**. Sale items show the original price crossed out. Reopening a list uses the saved prices. Use **Refresh all products and prices** when editing older lists to fetch current prices.

**Estimated total** includes the selected products, while **Picked up** includes only checked items. These are estimates before taxes and fees. [Woodman’s online prices may differ from in-store prices](https://www.woodmans-food.com/frequently-asked-questions/).

- When recipe and package units are comparable, the estimate rounds up to whole packages. An explicit count such as “350 g eggs (7 large eggs)” works with carton sizes. When the list shows **Buy 2 × 1 qt**, the line price covers both cartons. Otherwise the default is one package if the app cannot compare units. Use **Change** to adjust quantities or enter pounds. Selecting a different product recalculates quantities for its size and resets the manual override.
- An ≈ marks a store estimate. Items without a price or a required weight are left out of the totals and counted below them.
- Under your account’s **Settings**, turn off **Show prices** to hide prices and totals for yourself. Shared lists keep the same product prices and purchase quantities for everyone.

## Use on a phone

- **Without a server connection at the store**, choose **Save offline** while connected. Open the downloaded `woodmans-list.html` in a browser on your phone. It includes the current checks, product labels, locations and any thumbnails the server could embed. New checks in this copy last while the file stays open and do not sync. **Print** also works for paper or PDF.
- **For a list shared between your computer and phone**, sign in before building the list. Use the same account on both devices and select **My lists** to see saved lists. Guest lists stay in that browser on that exact origin, and are not imported when you sign in.
- **To run on a trusted private LAN**, stop the local-only server and bind to the computer’s private IPv4 address. In PowerShell, run `ipconfig` to find it. Replace the example below with your address. On the same Wi-Fi, open `http://192.168.1.42:8000/` using that address. The computer needs to stay awake for online features. Use the offline export before leaving Wi-Fi.

```powershell
$env:HOST = "192.168.1.42"
.\.venv\Scripts\python.exe app.py
```

The default host is `127.0.0.1` and the default `PORT` is `8000`. Plain HTTP is unencrypted. Use HTTPS for accounts across a network. Keep the local server private. It has open registration and lacks login throttling and password recovery. Behind an HTTPS reverse proxy, set `HTTPS_ONLY=1` for secure session cookies and disable response buffering for the build endpoint.

## Share a shopping list

1. Sign in and open a saved list. Choose **Share list → Create invite code**. Send the code privately to one person with access to the same installation. It expires in 24 hours and works once.
2. The recipient signs in and opens **My lists → Join a list** to enter the code. Joining gives access to the recipe, store, ZIP and shopping progress for just that list.
3. Use **Add items** to look up additional ingredients at the same store, up to 40 items total. Each batch is processed separately. **Edit a copy** builds a separate list. Shared lists refresh every five seconds while open and visible with no dialog open. Changes to separate items are saved independently. The latest check on the same item wins.
4. Owners can cancel an unused code or remove someone under **Manage sharing**. Deleting a list removes it for everyone. Members can leave from **My lists**. Removing access cannot recall a downloaded copy.

## Sign-in options

`AUTH_MODE=local` is the default for a fresh installation. Local signup, password login and guest lists need no identity provider. Optional providers require their own dependencies. Run each server in a separate shell, and restart it after changing configuration.

With either external provider, `AUTO_CREATE_ACCOUNTS=true` lets an authorized person get a private account on first sign-in. They enter a five-digit store ZIP once. Accounts are keyed by provider and subject ID and have no local password. Similar usernames are never linked automatically. The default `false` stops new accounts while preserving access to existing ones. Use the provider's access controls to revoke access.

Explicit email mappings are for linking existing local accounts. Verify ownership before configuring one. The target must already exist and keeps its local password. The following examples use fictional values. Keep your settings, database, and secrets outside Git.

### Google without Cloudflare

Create a web OAuth client for your own deployment in [Google Auth Platform](https://developers.google.com/identity/openid-connect/openid-connect). Register the exact redirect URI used below. For a phone or hosted site, replace localhost with your HTTPS hostname. HTTP localhost works on the computer running the app. Supply `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` through your server's environment.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-google.txt
$env:AUTH_MODE = "google"
$env:GOOGLE_REDIRECT_URI = "http://localhost:8000/auth/google/callback"
$env:GOOGLE_ALLOWED_EMAILS = "cook@example.com,shopper@example.com"
$env:AUTO_CREATE_ACCOUNTS = "true"
.\.venv\Scripts\python.exe app.py
```

Google mode requires a verified Google sign-in by default. Omitting `GOOGLE_ALLOWED_EMAILS` allows any verified Google account through this check. To explicitly link an existing account set `GOOGLE_ACCOUNTS` to JSON such as `{"cook@example.com":"cook"}`. Set `ALLOW_LOCAL_LOGIN=true` only on a trusted installation to offer **Sign in with Google** alongside guest access, password login and open local signup. The email allowlist only applies to Google sign-ins.

### Cloudflare Access

The default server supports local passwords and guest lists. It ignores Cloudflare identity headers. To use Google sign-in through Cloudflare Access, run a separate, loopback-only server for the tunnel. Both servers can share the same local accounts, ZIPs, settings and saved lists.

1. Choose whether to provision accounts automatically or provide explicit mappings. Omit the `accounts` object below if you have no existing accounts to link.
2. Protect the entire public hostname in [Cloudflare Access](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/self-hosted-public-app/). Choose Google and allow only the intended email addresses. Enable **Protect with Access** on the tunnel route and select the same team and application audience. Point the route to `http://127.0.0.1:8010`.
3. Create `instance/access.json` in the Git-ignored instance directory. Replace the example team name, [application AUD tag](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/authorization-cookie/validating-json/) and account mapping. Use the 64-character AUD from Access. Keep OAuth secrets and tunnel tokens out of this file.

```json
{
  "team": "example",
  "audience": "replace-with-the-64-character-application-aud-tag",
  "accounts": {
    "cook@example.com": "cook"
  }
}
```

4. In a separate PowerShell window at the project root, start the tunnel's app server.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-access.txt
$env:HOST = "127.0.0.1"
$env:PORT = "8010"
$env:HTTPS_ONLY = "1"
$env:AUTH_MODE = "cloudflare"
$env:AUTO_CREATE_ACCOUNTS = "true"
$env:CLOUDFLARE_ACCESS_CONFIG = "instance/access.json"
.\.venv\Scripts\python.exe app.py
```

The app verifies the signed Access token on every request. Local password and registration endpoints are disabled on the tunnel. With automatic creation enabled, grant new users access through the Cloudflare Allow policy. Review the policy before enabling this setting. Removing a user from the policy and revoking their session leaves their saved lists intact. **Sign out** ends the [Cloudflare Access session](https://developers.cloudflare.com/cloudflare-one/access-controls/access-settings/session-management/) across the team's apps. Your Google account stays signed in.

For compatibility, setting `CLOUDFLARE_ACCESS_CONFIG` alone selects Cloudflare mode. Use a fresh PowerShell window with no auth variables to start the default local server. Install both optional requirements files to include all provider tests.

## Implementation plan and data flow

1. **Parse** in `ingredients.py`. Preserve the recipe text and remove common quantities, units, and preparation notes from search terms.
2. **Find the store and search** in `woodmans.py`. When a lookup is needed, Playwright opens an isolated Chromium session, submits the ZIP, selects In-Store and checks the branch before reading visible result cards. Search once per distinct uncached term, sequentially. Stop on a store change or repeated search failures. The storefront can change, so keep its selectors and product parsing here.
3. **Build and save** in `app.py`. Flask streams newline-delimited JSON through Waitress with up to two active builds. Rank up to ten product cards and offer up to six options. The browser shows progress and keeps uncertain items for review. A successful build remembers the ZIP. Accounts store password hashes, ZIPs and lists in `instance/lists.sqlite3`. The session signing key is in `instance/session.key`. Keep both private and out of Git.
4. **Shop and export** in `templates/`, `static/` and `offline.py`. Online photos load from the product source. The offline exporter accepts only the expected Instacart thumbnail path and embeds small JPEGs when available. The illustration is original generated artwork. The locally bundled Fraunces and DM Sans fonts include their licenses in `static/`.

The Python server receives the recipe. ShopWoodman’s receives the ZIP and search terms. Guest lists use local browser storage. Store lookup requires internet and works only where the site offers a ZIP-based in-store selection. Review retailer terms and permissions before scaling beyond personal use.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pip install pytest
.\.venv\Scripts\python.exe -m pytest -q
```

Run the separate paste, autocomplete, list cache and price tests with `node --test tests/*.test.mjs` using Node 24. The app itself does not require Node.

The default suite uses isolated temporary databases and skips live access. To include a real Madison ZIP lookup, flour and garlic searches, and a thumbnail check, run the following.

```powershell
$env:LIVE_STORE = "1"
.\.venv\Scripts\python.exe -m pytest -q
Remove-Item Env:LIVE_STORE
```
