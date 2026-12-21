import {completionParts, corrections, formatPaste, ingredientRows, pantry, suggest, thumbnailPosition} from "./ingredients.js?v=3";
import {estimate, quote, selected} from "./pricing.js";
import {listCache} from "./list-cache.js";

const $ = selector => document.querySelector(selector);
const recipe = $("#recipe"), zip = $("#zip"), title = $("#title"), modal = $("#modal");
const content = $("#dialog-content");
const accessLogin = $("#account").hasAttribute("data-access");
const googleOnly = $("#account").hasAttribute("data-google-only");
let profile = {user: null, lists: []};
let trip, searching = false, recipeOrder = false;
let editCache;
let pendingSave = Promise.resolve();

function node(tag, text, className) {
  const el = document.createElement(tag);
  if (text) el.textContent = text;
  if (className) el.className = className;
  return el;
}

function action(label, click, className) {
  const el = node("button", label, className);
  el.onclick = click;
  return el;
}

function message(selector, text) {
  const el = $(selector);
  el.textContent = text || "";
  el.hidden = !text;
}

function dialog(name) {
  $("#dialog-title").textContent = name;
  content.replaceChildren();
  if (!modal.open) modal.showModal();
}
$("#dismiss").onclick = () => modal.close();

async function request(path, body, signal) {
  const response = await fetch("/api/" + path, body === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body), signal
  });
  if (!response.ok) {
    const info = await response.json().catch(() => ({}));
    const error = new Error(info.error || "The server couldn’t complete that request.");
    error.status = response.status;
    throw error;
  }
  return response;
}

const suggestions = $("#suggestions");
const meter = $("#line-meter");
let names = pantry, highlight = -1, reviewingPaste = false;
let dismissed = false;
let menuAnchor = 0;
request("ingredients").then(response => response.json()).then(catalog => {
  const known = new Set(pantry.map(name => name.replaceAll("-", " ")));
  names = pantry.concat(catalog.filter(name => !known.has(name.replaceAll("-", " "))));
  if (document.activeElement === recipe && !dismissed && highlight < 0) complete();
}).catch(() => { /* The local pantry still works when the catalog is offline. */ });

function dismissSuggestions() {
  dismissed = true;
  highlight = -1;
  suggestions.replaceChildren();
  suggestions.hidden = true;
  recipe.removeAttribute("aria-activedescendant");
}

function positionSuggestions(reveal = false) {
  if (suggestions.hidden) return;
  // Mirror just the text before the caret to measure wrapped lines and scrolling.
  const style = getComputedStyle(recipe);
  const line = parseFloat(style.lineHeight);
  meter.style.font = style.font;
  meter.style.lineHeight = style.lineHeight;
  meter.style.width = recipe.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight) + "px";
  meter.textContent = recipe.value.slice(0, menuAnchor) || " ";
  const baseline = parseFloat(style.paddingTop) + meter.scrollHeight;
  // A multiline paste may put the caret far below the first suggested fix.
  // Reveal that line once without fighting subsequent manual scrolling.
  if (reveal === true) {
    const minScroll = baseline - recipe.clientHeight;
    const maxScroll = baseline - line;
    recipe.scrollTop = Math.max(minScroll, Math.min(recipe.scrollTop, maxScroll));
  }
  const bottom = baseline - recipe.scrollTop;
  if (bottom <= 0 || bottom - line >= recipe.clientHeight) return dismissSuggestions();

  const rect = recipe.getBoundingClientRect();
  const viewport = window.visualViewport;
  const visibleTop = viewport?.offsetTop || 0;
  const visibleBottom = visibleTop + (viewport?.height || window.innerHeight);
  const below = visibleBottom - (rect.top + bottom) - 10;
  const above = rect.top + bottom - line - visibleTop - 10;
  const flip = below < suggestions.scrollHeight + 2 && above > below;
  suggestions.style.maxHeight = Math.max(48, flip ? above : below) + "px";
  suggestions.style.top = (flip ? bottom - line - suggestions.offsetHeight : bottom) + "px";
}

const rows = $("#ingredient-rows");
function alignRows() {
  rows.style.width = recipe.clientWidth + "px";
  rows.style.transform = `translateY(${-recipe.scrollTop}px)`;
  positionSuggestions();
}
recipe.addEventListener("scroll", alignRows);
new ResizeObserver(alignRows).observe(recipe);
window.addEventListener("scroll", positionSuggestions);
window.visualViewport?.addEventListener("resize", positionSuggestions);
window.visualViewport?.addEventListener("scroll", positionSuggestions);
recipe.addEventListener("blur", dismissSuggestions);
suggestions.addEventListener("pointerdown", event => event.preventDefault());

function renderMatch(option, match, first) {
  const icon = node("span", "", "match-icon");
  icon.setAttribute("aria-hidden", "true");
  const position = first && thumbnailPosition(match.name);
  if (position) {
    icon.classList.add("photo");
    icon.style.backgroundPosition = position;
  }
  const label = node("span");
  const typed = recipe.value.slice(match.start, recipe.selectionStart);
  if (match.original) {
    label.append(node("strong", match.name), node("del", match.original));
    option.setAttribute("aria-label", "Replace " + match.original + " with " + match.name);
  } else {
    const [prefix, middle, suffix] = completionParts(match.name, typed);
    label.append(node("strong", prefix), middle, node("strong", suffix));
    option.setAttribute("aria-label", match.name);
  }
  option.append(icon, label);
}

function complete() {
  dismissSuggestions();
  dismissed = false;
  if (recipe.selectionStart !== recipe.selectionEnd) return;
  const fixes = reviewingPaste ? corrections(recipe.value, names) : [];
  const matches = fixes.length ? fixes : suggest(recipe.value, recipe.selectionStart, names);
  for (const [i, match] of matches.entries()) {
    const option = node("div");
    option.setAttribute("role", "option");
    option.setAttribute("aria-selected", "false");
    renderMatch(option, match, i === 0);
    option.onclick = () => {
      recipe.setRangeText(match.name, match.start, match.end, "end");
      recipe.focus({preventScroll: true});
      updateCount();
      if (match.original) {
        reviewingPaste = true;
        complete();
      }
    };
    option.id = "match-" + i;
    suggestions.append(option);
  }
  if (!matches.length) return;
  menuAnchor = fixes.length ? fixes[0].end : recipe.selectionStart;
  suggestions.hidden = false;
  suggestions.scrollTop = 0;
  positionSuggestions(true);
}

recipe.onkeydown = event => {
  if (suggestions.hidden || event.isComposing) return;
  const choices = suggestions.children;
  if (event.key === "Escape") return dismissSuggestions();
  if (event.key === "Enter" && highlight >= 0) {
    event.preventDefault();
    choices[highlight].click();
  } else if (event.key === "ArrowDown" || (event.key === "ArrowUp" && highlight >= 0)) {
    event.preventDefault();
    choices[highlight]?.setAttribute("aria-selected", "false");
    highlight = (highlight + (event.key === "ArrowDown" ? 1 : -1) + choices.length) % choices.length;
    choices[highlight].setAttribute("aria-selected", "true");
    choices[highlight].scrollIntoView({block: "nearest"});
    recipe.setAttribute("aria-activedescendant", choices[highlight].id);
  } else if (event.key.startsWith("Arrow") || ["Home", "End"].includes(event.key)) {
    dismissSuggestions();
  }
};
recipe.onclick = () => {
  reviewingPaste = false;
  complete();
};
recipe.oninput = () => {
  updateCount();
  complete();
};

function insertList(text, append = false) {
  let value = formatPaste(text);
  if (!value) return message("#hint", "Copy some ingredients first.");
  let start = recipe.selectionStart, end = recipe.selectionEnd;
  if (append && recipe.value && start === end) {
    start = end = recipe.value.length;
    if (!recipe.value.endsWith("\n")) value = "\n" + value;
  }
  if (recipe.value.length - (end - start) + value.length > recipe.maxLength) {
    return message("#hint", "That paste is too long. Copy just the ingredients, up to 40 lines.");
  }
  recipe.setRangeText(value, start, end, "end");
  recipe.focus();
  updateCount();
  reviewingPaste = true;
  complete();
}
recipe.onpaste = event => {
  const text = event.clipboardData?.getData("text/plain");
  if (!text) return;
  event.preventDefault();
  insertList(text);
};
$("#paste").onclick = async () => {
  try {
    const text = await navigator.clipboard.readText();
    insertList(text, true);
  } catch {
    recipe.focus();
    message("#hint", "Touch and hold in the ingredients box and choose Paste, or press Ctrl+V or ⌘V.");
  }
};

$("#find").onclick = () => {
  dialog("Find a recipe");
  const form = node("form");
  form.id = "dish-search";
  const input = node("input");
  input.type = "search";
  input.placeholder = "e.g. pancakes";
  input.setAttribute("aria-label", "Recipe name");
  input.required = true;
  input.minLength = 2;
  input.maxLength = 80;
  const submit = node("button", "Search", "primary");
  const results = node("div");
  results.id = "dish-results";
  results.setAttribute("aria-live", "polite");
  form.append(input, submit);
  content.append(node("p", "Search TheMealDB by dish name. Pick a recipe to fill the ingredients and edit them before shopping."), form, results);
  input.focus();
  form.onsubmit = async event => {
    event.preventDefault();
    submit.disabled = true;
    results.textContent = "Searching…";
    try {
      const dishes = await (await request("recipes", {query: input.value})).json();
      results.textContent = dishes.length ? "" : "No recipes found. Try a shorter name or another dish.";
      for (const dish of dishes) {
        const select = action(dish.name, () => {
          if (recipe.value.trim() && !confirm("Replace the current ingredients with this recipe?")) return;
          recipe.value = dish.lines.join("\n");
          setEditCache(null);
          title.value = dish.name.slice(0, title.maxLength);
          recipe.scrollTop = 0;
          updateCount();
          modal.close();
        }, "choice");
        select.append(node("small", dish.lines.length + " ingredients · " + dish.lines.slice(0, 3).join(", ") + "…"));
        results.append(select);
      }
    } catch (err) {
      results.textContent = err.message;
    } finally {
      submit.disabled = false;
    }
  };
};

function deleteIngredient({start, end}, index, keyboard) {
  const scroll = recipe.scrollTop;
  recipe.setRangeText("", start, end, "preserve");
  if (!recipe.value.trim()) recipe.value = "";
  recipe.scrollTop = scroll;
  updateCount();
  if (keyboard) {
    const buttons = rows.querySelectorAll("button");
    (buttons[index] || buttons[buttons.length - 1] || recipe).focus();
  }
}

// Mirror the textarea's wrapping so each button stays on its ingredient's first line.
function renderIngredientRows() {
  const fragment = document.createDocumentFragment();
  let count = 0;
  for (const row of ingredientRows(recipe.value)) {
    const block = node("div");
    block.append(node("span", row.line));
    if (row.line.trim()) {
      const index = count++;
      const button = action("Delete", event => deleteIngredient(row, index, event.detail === 0));
      button.type = "button";
      button.setAttribute("aria-label", "Delete " + row.line.trim());
      block.append(button);
    }
    fragment.append(block);
  }
  rows.replaceChildren(fragment);
  alignRows();
  return count;
}

// Keyboard focus can move to a button outside the textarea's visible area.
rows.addEventListener("focusin", event => {
  if (!event.target.matches(":focus-visible")) return;
  const button = event.target.getBoundingClientRect();
  const box = recipe.getBoundingClientRect();
  if (button.top < box.top) recipe.scrollTop += button.top - box.top;
  if (button.bottom > box.bottom) recipe.scrollTop += button.bottom - box.bottom;
  alignRows();
});

const cleanup = $("#cleanup");
let preview = null;
cleanup.onclick = async () => {
  if (preview) {
    recipe.value = preview.original;
    recipe.scrollTop = preview.scroll;
    preview = null;
    updateCount();
    return;
  }
  const original = recipe.value, scroll = recipe.scrollTop;
  dismissSuggestions();
  cleanup.disabled = true;
  try {
    const data = await (await request("cleanup", {recipe: original})).json();
    if (recipe.value !== original || searching || trip) return;
    const cleaned = data.lines.join("\n");
    if (cleaned === original) return message("#hint", "These ingredients are already clean.");
    preview = {original, cleaned, scroll};
    recipe.value = cleaned;
    recipe.scrollTop = 0;
    updateCount();
    message("#hint", cleaned
      ? "Check the first choice for each alternative. You can undo cleanup until you edit."
      : "Cleanup skipped cooking water. Add an ingredient or undo cleanup.");
  } catch (err) {
    if (recipe.value === original) message("#hint", err.message);
  } finally {
    cleanup.disabled = searching;
  }
};

function updateCount() {
  reviewingPaste = false;
  dismissSuggestions();
  message("#hint", "");
  const count = renderIngredientRows();
  if (preview && preview.cleaned !== recipe.value) preview = null;
  cleanup.hidden = !count && !preview;
  cleanup.textContent = preview ? "Undo cleanup" : "Clean up ingredients";
  $("#count").textContent = count + (count === 1 ? " ingredient" : " ingredients");
  $("#clear").disabled = !recipe.value;
  recipe.setCustomValidity("");
}
$("#clear").onclick = () => {
  recipe.value = "";
  setEditCache(null);
  updateCount();
  recipe.focus();
};
$("#sample").onclick = () => {
  if (recipe.value.trim() && !confirm("Replace these ingredients with the sample?")) return;
  setEditCache(null);
  recipe.value = "2 cups all-purpose flour\n1 tbsp baking powder\n2 tbsp sugar\n2 large eggs\n1 ½ cups whole milk\n3 tbsp unsalted butter, melted";
  title.value = "Sunday pancakes";
  updateCount();
};

function setEditCache(cache) {
  editCache = cache;
  $("#refresh-all").checked = false;
  showRefreshOption();
}
function showRefreshOption() {
  $("#refresh-option").hidden = !editCache || editCache.request.zip !== zip.value;
}
zip.addEventListener("input", showRefreshOption);

function editor(clear = false) {
  preview = null;
  if (clear) recipe.value = title.value = "";
  zip.value = clear ? profile.zip || "" : trip?.zip || zip.value;
  // If the store lookup failed before returning a branch, retry with the
  // original snapshot instead of discarding all successful searches.
  if (clear || trip.store) setEditCache(clear ? null : listCache(trip));
  else showRefreshOption();
  updateCount();
  trip = null;
  $("#trip").hidden = true;
  $("#editor").hidden = false;
  window.scrollTo(0, 0);
}
$("#new").onclick = () => editor(true);
$("#edit").onclick = () => {
  recipe.value = trip.recipe;
  title.value = trip.name;
  editor();
};

async function setProfile(data) {
  await pendingSave;
  setEditCache(null);
  if ((accessLogin || googleOnly) && !data.user) throw new Error("Couldn’t load your account. Refresh to try again.");
  profile = data.user ? data : JSON.parse(localStorage.getItem("guest") || '{"lists":[]}');
  $("#account span").textContent = profile.user || "Sign in";
  zip.value = profile.zip || "";
  if (trip) editor(true);
  modal.close();
  if (profile.user && !profile.zip) welcome();
}

async function signOut() {
  await pendingSave;
  if (accessLogin) return window.location.replace("/cdn-cgi/access/logout");
  const response = await request("account/logout", {});
  if (googleOnly) return window.location.replace("/");
  await setProfile(await response.json());
  editor(true);
}

function welcome() {
  dialog("Welcome to Woodman’s Run");
  const form = $("#welcome-form").content.firstElementChild.cloneNode(true);
  const input = form.elements.zip;
  const alert = form.querySelector("[role=alert]");
  const submit = form.querySelector(".primary");
  $("#dismiss").hidden = true;
  modal.oncancel = event => event.preventDefault();
  modal.addEventListener("close", () => {
    $("#dismiss").hidden = false;
    modal.oncancel = null;
  }, {once:true});
  form.querySelector('[type="button"]').onclick = signOut;
  form.onsubmit = async event => {
    event.preventDefault();
    submit.disabled = true;
    try {
      await setProfile(await (await request("onboard", {user: profile.user, zip: input.value})).json());
    } catch (err) {
      alert.hidden = false;
      alert.textContent = err.message;
      submit.disabled = false;
    }
  };
  content.append(form);
  input.focus();
}

function shoppingSettings() {
  const section = node("details", "", "settings");
  section.open = true;
  const label = node("label", "", "row");
  const toggle = node("input");
  toggle.type = "checkbox";
  toggle.setAttribute("role", "switch");
  toggle.setAttribute("aria-describedby", "merge-help");
  toggle.disabled = true;
  const help = node("small", "Add matching quantities on new lists. For example, 2 cups of flour and 1 cup become one 3-cup item. Saved lists stay as they are.");
  help.id = "merge-help";
  const status = node("small", "Loading…");
  status.setAttribute("role", "status");
  const user = profile.user;
  label.append(node("span", "Merge repeated ingredients"), toggle);
  const priceLabel = node("label", "", "row");
  const prices = node("input");
  prices.type = "checkbox";
  prices.setAttribute("role", "switch");
  prices.checked = profile.showPrices !== false;
  prices.disabled = true;
  priceLabel.append(node("span", "Show prices"), prices);
  section.append(node("summary", "Settings"), label, help, priceLabel,
    node("small", "Show product prices and estimated totals on your lists."), status);

  async function sync(field) {
    toggle.disabled = prices.disabled = true;
    const save = Boolean(field);
    status.textContent = save ? "Saving…" : "Loading…";
    try {
      const body = save ? {user, [field]: field === "showPrices" ? prices.checked : toggle.checked} : undefined;
      const data = await (await request("settings", body)).json();
      toggle.checked = data.mergeIngredients;
      prices.checked = data.showPrices !== false;
      toggle.disabled = prices.disabled = false;
      if (profile.user === user && profile.showPrices !== prices.checked) {
        profile.showPrices = prices.checked;
        if (trip) render();
      }
      status.textContent = save ? "Saved to your account" : "";
    } catch (err) {
      if (save) {
        const changed = field === "showPrices" ? prices : toggle;
        changed.checked = !changed.checked;
        prices.disabled = toggle.disabled = false;
      }
      status.textContent = err.message;
      if (!section.isConnected) message("#notice", err.message);
    }
  }
  toggle.onchange = () => { pendingSave = pendingSave.then(() => sync("mergeIngredients")); };
  prices.onchange = () => { pendingSave = pendingSave.then(() => sync("showPrices")); };
  pendingSave.then(() => sync(false));
  return section;
}

function account(signup = false) {
  if (profile.user) {
    dialog("Your account");
    content.append(node("p", profile.user + " · Store ZIP " + profile.zip),
      node("p", "Use a different ZIP on your next list to update your saved store area."),
      shoppingSettings(),
      action("Sign out", signOut, "primary"));
    return;
  }
  dialog(signup ? "Create an account" : "Sign in");
  const form = $("#account-form").content.firstElementChild.cloneNode(true);
  if (signup) form.querySelectorAll(".google-button,.divider").forEach(el => el.remove());
  const fields = form.elements;
  fields.zip.parentElement.hidden = !signup;
  fields.zip.required = signup;
  fields.zip.value = signup ? zip.value : "";
  if (signup) fields.password.autocomplete = "new-password";
  const submit = form.querySelector(".primary");
  submit.textContent = signup ? "Create account" : "Sign in";
  const switcher = form.querySelector('[type="button"]');
  switcher.textContent = signup ? "Already registered? Sign in" : "Create an account";
  switcher.onclick = () => account(!signup);
  form.onsubmit = async event => {
    event.preventDefault();
    submit.disabled = true;
    try {
      const result = await request("account/" + (signup ? "signup" : "login"),
        Object.fromEntries(new FormData(form)));
      await setProfile(await result.json());
    } catch (err) {
      const alert = form.querySelector('[role="alert"]');
      alert.hidden = false;
      alert.textContent = err.message;
    } finally { submit.disabled = false; }
  };
  content.append(form);
  fields.user.focus();
}
$("#account").onclick = () => account();

const ownerOf = doc => doc.sharing?.owner || profile.user;
const sameList = (a, b) => a?.id === b.id && ownerOf(a) === ownerOf(b);

function save(doc, remove = false, rememberZip = false) {
  profile.lists = profile.lists.filter(item => !sameList(item, doc));
  if (!remove) profile.lists.unshift(doc);
  if (rememberZip && doc.store) profile.zip = doc.zip;
  const user = profile.user;
  if (user) {
    const body = {user, list: remove ? null : structuredClone(doc), rememberZip};
    pendingSave = pendingSave.then(() => request("lists/" + doc.id, body))
      .catch(err => message("#notice", "Changes weren’t saved. " + err.message));
  } else {
    try { localStorage.setItem("guest", JSON.stringify(profile)); }
    catch { message("#notice", "Browser storage is full or disabled. Print this list to keep it."); }
  }
}

async function library() {
  await pendingSave;
  if (profile.user) {
    const fresh = await (await request("profile")).json();
    if (fresh.user !== profile.user) return setProfile(fresh);
    profile = fresh;
  }
  dialog("My lists");
  if (profile.user) content.append(action("Join a list", joinList, "invite-action"));
  content.append(node("p", profile.user ? "Lists stay private until you share them." :
    "Saved in this browser. Sign in before building a list to open it on other devices."));
  if (!profile.lists.length) content.append(node("strong", "No lists yet."));
  for (const doc of profile.lists) {
    const row = node("div", "", "saved");
    const open = action(doc.name, () => {
      trip = doc;
      modal.close();
      showTrip();
    });
    const member = ownerOf(doc) !== profile.user;
    if (doc.sharing) open.append(node("small", member ? "From " + ownerOf(doc) : "Shared by you", "shared-label"));
    open.append(node("small", [doc.store || doc.zip, doc.items.length + " items",
      new Date(doc.created).toLocaleDateString()].join(" · ")));
    row.append(open, action(member ? "Leave" : "Delete", async () => {
      if (!confirm((member ? "Leave" : "Delete") + " “" + doc.name + "”" +
          (!member && doc.sharing ? " for everyone" : "") + "?")) return;
      try {
        if (member) await changeList(doc, {action:"leave"});
        else save(doc, true);
        if (sameList(trip, doc)) editor(true);
        await library();
      } catch (err) { message("#notice", err.message); modal.close(); }
    }));
    content.append(row);
  }
  content.append(action("New list", () => { modal.close(); editor(true); }));
}
$("#library").onclick = () => library().catch(err => message("#notice", err.message));

function householdPath(doc) {
  return "household/" + encodeURIComponent(ownerOf(doc)) + "/" + doc.id;
}

let changeNumber = 0, polling = false;
function changeList(doc, change) {
  const user = profile.user;
  const path = householdPath(doc);
  const sequence = ++changeNumber;
  const task = pendingSave.then(async () => {
    const result = await (await request(path, {user, ...change})).json();
    // Don't replace a newer optimistic checkmark with an earlier response.
    if (trip === doc && sequence === changeNumber && !result.left) {
      trip = result;
      render();
    }
    return result;
  });
  pendingSave = task.catch(() => {});
  return task;
}

function updateItem(item, action) {
  if (!profile.user) return save(trip);
  const doc = trip;
  changeList(doc, {action, position: doc.items.indexOf(item), raw: item.raw,
    checked:item.checked, index:item.index, buyMilli:item.buyMilli}).catch(err => {
    message("#notice", "Change wasn’t saved. " + err.message);
    if (trip === doc) refreshList(true);
  });
}

async function refreshList(force = false) {
  if (!trip || polling || searching || document.hidden || modal.open || !profile.user ||
      (!force && !trip.sharing)) return;
  polling = true;
  const doc = trip, sequence = changeNumber;
  try {
    await pendingSave;
    if (trip !== doc) return;
    const latest = await (await request(householdPath(doc))).json();
    if (trip !== doc || modal.open || sequence !== changeNumber) return;
    if (JSON.stringify(latest) !== JSON.stringify(doc)) {
      trip = latest;
      render();
    }
    if ($("#sync-info").dataset.offline) {
      delete $("#sync-info").dataset.offline;
      render();
    }
  } catch (err) {
    if (trip !== doc) return;
    if (err.status === 404) {
      editor(true);
      message("#notice", "This list is no longer available.");
    } else {
      $("#sync-info").textContent = "Updates paused · Retrying…";
      $("#sync-info").dataset.offline = "true";
    }
  } finally { polling = false; }
}
setInterval(refreshList, 5000);
document.addEventListener("visibilitychange", () => refreshList());

function joinList() {
  dialog("Join a list");
  const form = node("form");
  const label = node("label", "Invite code");
  const input = node("input");
  input.required = true;
  input.autocomplete = "off";
  input.spellcheck = false;
  label.append(input);
  const status = node("p");
  status.setAttribute("role", "status");
  const submit = node("button", "Join list", "primary");
  form.append(label, status, submit);
  content.append(node("p", "Ask the list owner for a one-time code. Your other lists stay private."), form);
  form.onsubmit = async event => {
    event.preventDefault();
    submit.disabled = true;
    try {
      const response = await request("join", {user:profile.user, code:input.value});
      trip = await response.json();
      modal.close();
      showTrip();
    } catch (err) { status.textContent = err.message; submit.disabled = false; }
  };
  input.focus();
}

function sharingDialog() {
  dialog("Share this list");
  const doc = trip;
  const status = node("p");
  status.setAttribute("role", "status");
  async function manage(action, member) {
    for (const el of content.querySelectorAll("button")) el.disabled = true;
    try {
      await changeList(doc, {action, member});
      if (status.isConnected && modal.open) sharingDialog();
    } catch (err) {
      status.textContent = err.message;
      for (const el of content.querySelectorAll("button")) el.disabled = false;
    }
  }
  content.append(node("p", "Anyone you invite can see this recipe and store ZIP, add items, change products and check off purchases."));
  if (doc.sharing?.code) {
    const code = node("input", "", "invite-code");
    code.readOnly = true;
    code.value = doc.sharing.code;
    code.setAttribute("aria-label", "One-time invite code");
    code.onclick = () => code.select();
    const buttons = node("div", "", "row");
    buttons.append(action("Copy code", async () => {
      try {
        await navigator.clipboard.writeText(code.value);
        status.textContent = "Code copied.";
      } catch { code.select(); status.textContent = "Copy the selected code."; }
    }), action("Cancel invite", () => manage("cancel")));
    content.append(node("p", "Send this code privately. It works once within 24 hours. Sign in and open My lists → Join a list to use it."), code, buttons);
  } else {
    content.append(action("Create invite code", () => manage("invite"), "primary"));
  }
  content.append(status);
  for (const member of doc.sharing?.members || []) {
    const row = node("div", "", "row member");
    row.append(node("strong", member), action("Remove", () => {
      if (confirm("Remove " + member + " from this list?")) manage("remove", member);
    }));
    content.append(row);
  }
}
$("#share-list").onclick = async () => {
  await pendingSave;
  if (trip) sharingDialog();
};

$("#add-items").onclick = () => {
  dialog("Add items");
  const doc = trip;
  const form = node("form");
  const input = node("textarea");
  input.placeholder = "2 cups rice\n1 bell pepper";
  input.required = true;
  input.maxLength = 8500;
  input.setAttribute("aria-label", "Additional ingredients");
  const status = node("p", "One ingredient per line. Room for " + (40 - doc.items.length) + " more.");
  status.setAttribute("role", "status");
  const submit = node("button", "Add to list", "primary");
  form.append(input, status, submit);
  content.append(node("p", "Look up new items at Woodman’s " + doc.store + "."), form);
  form.onsubmit = async event => {
    event.preventDefault();
    submit.disabled = input.disabled = true;
    const controller = new AbortController();
    const cancel = () => controller.abort();
    modal.addEventListener("close", cancel, {once:true});
    try {
      status.textContent = "Finding items…";
      const response = await request("build", {zip:doc.zip, recipe:input.value}, controller.signal);
      let items, store, done = false;
      for await (const data of events(response)) {
        if (data.error) throw new Error(data.error);
        if (data.items) items = data.items;
        if (data.store) store = data.store;
        if (data.query) {
          status.textContent = "Looking up " + data.query + "…";
          for (const item of items.filter(it => it.query === data.query)) {
            Object.assign(item, data, {index:data.matched ? 0 : -1});
          }
        }
        if (data.done) done = true;
      }
      if (!done || !store) throw new Error("Search interrupted. Try again.");
      if (!form.isConnected || !modal.open || trip !== doc) return;
      await changeList(doc, {action:"append", items, store, zip:doc.zip});
      if (form.isConnected) modal.close();
    } catch (err) {
      status.textContent = err.message;
      submit.disabled = input.disabled = false;
    } finally { modal.removeEventListener("close", cancel); }
  };
  input.focus();
};

function pricedName(name, cost) {
  const line = node("span", "", "priced-name");
  line.append(node("strong", name));
  if (cost && profile.showPrices !== false) {
    const tag = node("span", cost.label, "item-price");
    if (cost.original) {
      const old = node("del", cost.original);
      old.setAttribute("aria-label", "Was " + cost.original);
      tag.append(old);
    }
    line.append(tag);
  }
  return line;
}

function purchaseForm(item, cost) {
  const form = node("form", "", "purchase");
  const unit = cost.weight ? "Pounds" : selected(item).price.unit === "each" ? "Quantity" : "Packages";
  const label = node("label", unit);
  const input = node("input");
  input.type = "number";
  input.inputMode = cost.weight ? "decimal" : "numeric";
  input.min = input.step = cost.weight ? "0.001" : "1";
  input.max = "999";
  input.required = true;
  input.value = cost.milli === null ? "" : cost.milli / 1000;
  input.placeholder = cost.weight ? "lb" : "Qty";
  label.append(input);
  const submit = node("button", "Apply", "primary");
  form.append(label, node("span", cost.rate + (cost.weight ? "" : " each")), submit);
  form.onsubmit = event => {
    event.preventDefault();
    item.buyMilli = Math.round(input.valueAsNumber * 1000);
    modal.close();
    render();
    updateItem(item, "quantity");
  };
  return form;
}
function locationOf(product) {
  return [product.aisle ? "Aisle " + product.aisle : product.department,
    product.shelf && "Shelf " + product.shelf].filter(Boolean).join(" · ") || "Location unavailable";
}

function photo(parent, product) {
  if (!product?.image) return;
  const img = node("img");
  img.alt = "";
  img.onerror = () => img.remove();
  img.src = product.image;
  parent.append(img);
}

function choose(item) {
  dialog(item.raw);
  if (item.sources?.length) {
    const breakdown = node("ul", "", "breakdown");
    for (const line of item.sources) breakdown.append(node("li", line));
    content.append(node("strong", "Combined from your recipe"), breakdown);
  }
  content.append(node("p", "Showing results for “" + item.query + "” at " + (trip.store || trip.zip)));
  const current = quote(item);
  if (current && profile.showPrices !== false) content.append(purchaseForm(item, current));
  for (const [i, product] of (item.choices || []).entries()) {
    const option = action("", () => {
      if (item.index !== i) delete item.buyMilli;
      item.index = i;
      item.checked = false;
      modal.close();
      render();
      updateItem(item, "choose");
    }, "choice");
    photo(option, product);
    option.setAttribute("aria-pressed", String(item.index === i));
    const cost = profile.showPrices !== false && quote(item, product);
    const copy = node("span", "", "copy");
    copy.append(pricedName(product.name, cost));
    copy.append(node("small", [product.size, cost?.cents != null && cost.detail, locationOf(product)].filter(Boolean).join(" · ")));
    option.append(copy);
    content.append(option);
  }
  const link = node("a", "Search ShopWoodman’s ↗");
  const base = "https://shopwoodmans.com/store/woodmans-food-markets/s?k=";
  link.href = item.url?.startsWith(base) ? item.url : base + encodeURIComponent(item.query);
  link.target = "_blank";
  link.rel = "noopener";
  content.append(link);
  if (selected(item)) content.append(action("Keep ingredient without a product", () => {
    item.index = -1;
    delete item.buyMilli;
    modal.close();
    render();
    updateItem(item, "choose");
  }));
}

function sortKey(item) {
  const p = selected(item);
  if (p?.aisle) return "1-" + p.aisle + "-" + p.shelf;
  return p?.department ? "2-" + p.department : "3";
}

function progress() {
  const count = trip.items.filter(item => searching ? item.choices || item.problem : item.checked).length;
  $("progress").max = trip.items.length;
  $("progress").value = count;
  $("#progress-label").textContent = searching && !trip.store ? "Finding your store…" :
    count + " of " + trip.items.length + (searching ? " searched…" : " picked up");
  $("#estimate").hidden = searching || profile.showPrices === false;
  if (!$("#estimate").hidden) {
    const totals = estimate(trip.items);
    $("#list-total").textContent = totals.total;
    $("#cart-total").textContent = totals.cart;
    message("#price-note", totals.note);
  }
}

function orderedItems() {
  const items = [...trip.items];
  if (!recipeOrder && !searching) {
    items.sort((a,b) => sortKey(a).localeCompare(sortKey(b), "en", {numeric:true}));
  }
  return items;
}

function render() {
  $("#trip-title").textContent = trip.name;
  $("#list-actions").hidden = !profile.user || !trip.store || searching;
  $("#share-list").hidden = ownerOf(trip) !== profile.user;
  $("#share-list").textContent = trip.sharing ? "Manage sharing" : "Share list";
  $("#sync-info").textContent = ownerOf(trip) !== profile.user ? "From " + ownerOf(trip) :
    trip.sharing?.count ? "Shared · " + trip.sharing.count + " joined" : "";
  $("#edit").textContent = trip.sharing ? "← Edit a copy" : "← Edit ingredients";
  $("#add-items").disabled = trip.items.length >= 40;
  $("#branch").textContent = [trip.store && "Woodman’s " + trip.store, "ZIP " + trip.zip].filter(Boolean).join(" · ");
  message("#issue", trip.error);
  progress();
  $("#items").replaceChildren();
  for (const item of orderedItems()) {
    const product = selected(item);
    const row = node("div", "", "item");
    const check = node("input");
    check.type = "checkbox";
    check.checked = !!item.checked;
    check.disabled = searching;
    check.setAttribute("aria-label", item.label || item.raw);
    row.classList.toggle("checked", check.checked);
    check.onchange = () => {
      item.checked = check.checked;
      row.classList.toggle("checked", check.checked);
      progress();
      updateItem(item, "check");
    };
    row.append(check);
    photo(row, product);
    const copy = node("div", "", "copy");
    const cost = profile.showPrices !== false && quote(item, product);
    copy.append(pricedName(item.label || item.raw, cost));
    if (product) copy.append(node("small", [product.name, product.size, cost?.detail].filter(Boolean).join(" · ")));
    const status = item.problem || (item.choices?.length ? "Review matches" :
      item.choices ? "No matches" : searching ? "Searching…" : "Not searched");
    row.append(copy, node("span", product ? locationOf(product) : status, product ? "place" : "place review"));
    const button = action(product ? "Change" : "Review", () => choose(item));
    button.disabled = searching;
    row.append(button);
    $("#items").append(row);
  }
}

function showTrip() {
  $("#editor").hidden = true;
  $("#trip").hidden = false;
  recipeOrder = false;
  $("#sort").textContent = "Recipe order";
  render();
  window.scrollTo(0, 0);
}
$("#sort").onclick = () => {
  recipeOrder = !recipeOrder;
  $("#sort").textContent = recipeOrder ? "Sort by aisle" : "Recipe order";
  render();
};
$("#print-list").onclick = () => window.print();
$("#download").onclick = async event => {
  const button = event.currentTarget;
  button.disabled = true;
  button.textContent = "Saving…";
  try {
    const rows = orderedItems().map(item => {
      const p = selected(item);
      const cost = profile.showPrices !== false && quote(item);
      return {
        raw: item.label || item.raw, checked: item.checked, image: p?.image || "",
        place: p ? locationOf(p) : "Unmatched",
        price: cost?.label || "",
        product: p ? [p.name, p.size, cost?.cents != null && cost.detail].filter(Boolean).join(" · ") : ""
      };
    });
    const totals = profile.showPrices !== false ? estimate(trip.items) : undefined;
    const response = await request("export", {rows, title: trip.name, store: $("#branch").textContent,
      total:totals?.total, note:totals?.note});
    const link = node("a");
    link.href = URL.createObjectURL(await response.blob());
    link.download = "woodmans-list.html";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 60000);
  } catch (err) {
    message("#notice", "Download failed. " + err.message);
  } finally {
    button.textContent = "Save offline";
    button.disabled = false;
  }
};

function busy(active) {
  searching = active;
  for (const button of document.querySelectorAll("button")) button.disabled = active;
  $("#recipe-form").inert = active;
  updateCount();
}

async function* events(response) {
  let partial = "";
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  while (true) {
    const {value, done} = await reader.read();
    if (done) break;
    const lines = (partial + value).split("\n");
    partial = lines.pop();
    for (const line of lines) yield JSON.parse(line);
  }
}

$("#recipe-form").onsubmit = async event => {
  event.preventDefault();
  if (searching) return;
  message("#notice", "");
  busy(true);
  let finished = false;
  try {
    await pendingSave;
    const cache = !$("#refresh-all").checked && editCache?.request.zip === zip.value ? editCache : null;
    // An untouched preview can be built from the original to retain recipe
    // notes and the breakdown of merged amounts. Manual edits take priority.
    const text = preview?.original ?? recipe.value;
    const response = await request("build", {zip: zip.value, recipe: text, cleanup: !!preview, reuse: cache?.request});
    for await (const data of events(response)) {
      if (data.id) {
        trip = {...data, name: title.value.trim() || "Shopping list", recipe: text, created: Date.now()};
        showTrip();
      } else if (data.store) {
        trip.store = data.store;
        cache?.restore(trip);
        setEditCache(null);
      } else if (data.query) {
        for (const item of trip.items.filter(it => it.query === data.query)) {
          Object.assign(item, data, {index: data.matched ? 0 : -1});
        }
      } else if (data.error) throw new Error(data.error);
      else if (data.done) finished = true;
      render();
    }
    if (!finished) throw new Error("Search interrupted. Edit your ingredients to retry.");
  } catch (err) {
    if (trip) trip.error = err.message;
    else message("#notice", err.message);
  } finally {
    busy(false);
    if (trip) {
      if (trip.items.some(item => item.problem)) trip.error ||= "Some searches failed. Edit ingredients to retry.";
      render();
      if (trip.store) save(trip, false, true);
    }
  }
};

busy(true);
request("profile").then(response => response.json()).then(setProfile)
  .catch(() => message("#notice", "Couldn’t load saved lists. Refresh to try again."))
  .finally(() => {
    if ((!accessLogin && !googleOnly) || profile.user) busy(false);
  });
