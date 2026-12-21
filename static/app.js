import {completionParts, corrections, formatPaste, pantry, suggest, thumbnailPosition} from "./ingredients.js";

const $ = selector => document.querySelector(selector);
const recipe = $("#recipe"), zip = $("#zip"), title = $("#title"), modal = $("#modal");
const content = $("#dialog-content");
let profile = {user: null, lists: []};
let trip, searching = false, recipeOrder = false;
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

async function request(path, body) {
  const response = await fetch("/api/" + path, body === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)
  });
  if (!response.ok) {
    const info = await response.json().catch(() => ({}));
    throw new Error(info.error || "The server couldn’t complete that request.");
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

recipe.addEventListener("scroll", positionSuggestions);
new ResizeObserver(positionSuggestions).observe(recipe);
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

function updateCount() {
  reviewingPaste = false;
  dismissSuggestions();
  message("#hint", "");
  const count = recipe.value.split(/\n/).filter(line => line.trim()).length;
  $("#count").textContent = count + (count === 1 ? " ingredient" : " ingredients");
  $("#clear").disabled = !recipe.value;
  recipe.setCustomValidity("");
}
$("#clear").onclick = () => {
  recipe.value = "";
  updateCount();
  recipe.focus();
};
$("#sample").onclick = () => {
  if (recipe.value.trim() && !confirm("Replace these ingredients with the sample?")) return;
  recipe.value = "2 cups all-purpose flour\n1 tbsp baking powder\n2 tbsp sugar\n2 large eggs\n1 ½ cups whole milk\n3 tbsp unsalted butter, melted";
  title.value = "Sunday pancakes";
  updateCount();
};

function editor(clear = false) {
  if (clear) recipe.value = title.value = "";
  zip.value = clear ? profile.zip || "" : trip?.zip || zip.value;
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
  profile = data.user ? data : JSON.parse(localStorage.getItem("guest") || '{"lists":[]}');
  $("#account span").textContent = profile.user || "Sign in";
  zip.value = profile.zip || "";
  if (trip) editor(true);
  modal.close();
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
  section.append(node("summary", "Settings"), label, help, status);

  async function sync(save) {
    toggle.disabled = true;
    status.textContent = save ? "Saving…" : "Loading…";
    try {
      const body = save ? {user, mergeIngredients: toggle.checked} : undefined;
      const data = await (await request("settings", body)).json();
      toggle.checked = data.mergeIngredients;
      toggle.disabled = false;
      status.textContent = save ? "Saved to your account" : "";
    } catch (err) {
      if (save) {
        toggle.checked = !toggle.checked;
        toggle.disabled = false;
      }
      status.textContent = err.message;
      if (!section.isConnected) message("#notice", err.message);
    }
  }
  toggle.onchange = () => { pendingSave = pendingSave.then(() => sync(true)); };
  pendingSave.then(() => sync(false));
  return section;
}

function account(signup = false) {
  if (profile.user) {
    dialog("Your account");
    content.append(node("p", profile.user + " · Store ZIP " + profile.zip),
      node("p", "Use a different ZIP on your next list to update your saved store area."),
      shoppingSettings(),
      action("Sign out", async () => {
        await pendingSave;
        await setProfile(await (await request("account/logout", {})).json());
        editor(true);
      }, "primary"));
    return;
  }
  dialog(signup ? "Create an account" : "Sign in");
  const form = $("#account-form").content.firstElementChild.cloneNode(true);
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

function save(doc, remove = false, rememberZip = false) {
  profile.lists = profile.lists.filter(item => item.id !== doc.id);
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
  content.append(node("p", profile.user ? "Saved to your account." :
    "Saved in this browser. Sign in before building a list to open it on other devices."));
  if (!profile.lists.length) content.append(node("strong", "No lists yet."));
  for (const doc of profile.lists) {
    const row = node("div", "", "saved");
    const open = action(doc.name, () => {
      trip = doc;
      modal.close();
      showTrip();
    });
    open.append(node("small", [doc.store || doc.zip, doc.items.length + " items",
      new Date(doc.created).toLocaleDateString()].join(" · ")));
    row.append(open, action("Delete", () => {
      if (!confirm("Delete “" + doc.name + "”?")) return;
      save(doc, true);
      if (trip?.id === doc.id) editor(true);
      library();
    }));
    content.append(row);
  }
  content.append(action("New list", () => { modal.close(); editor(true); }));
}
$("#library").onclick = () => library().catch(err => message("#notice", err.message));

const selected = item => item.choices?.[item.index];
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
  for (const [i, product] of (item.choices || []).entries()) {
    const option = action("", () => {
      item.index = i;
      item.checked = false;
      modal.close();
      render();
      save(trip);
    }, "choice");
    photo(option, product);
    const copy = node("span", product.name, "copy");
    copy.append(node("small", [product.size, locationOf(product)].filter(Boolean).join(" · ")));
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
    modal.close();
    render();
    save(trip);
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
      save(trip);
    };
    row.append(check);
    photo(row, product);
    const copy = node("div", "", "copy");
    copy.append(node("strong", item.label || item.raw));
    if (product) copy.append(node("small", [product.name, product.size].filter(Boolean).join(" · ")));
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
      return {
        raw: item.label || item.raw, checked: item.checked, image: p?.image || "",
        place: p ? locationOf(p) : "Unmatched",
        product: p ? [p.name, p.size].filter(Boolean).join(" · ") : ""
      };
    });
    const response = await request("export", {rows, title: trip.name, store: $("#branch").textContent});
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
    const response = await request("build", {zip: zip.value, recipe: recipe.value});
    for await (const data of events(response)) {
      if (data.id) {
        trip = {...data, name: title.value.trim() || "Shopping list", recipe: recipe.value, created: Date.now()};
        showTrip();
      } else if (data.store) trip.store = data.store;
      else if (data.query) {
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
  .finally(() => busy(false));
