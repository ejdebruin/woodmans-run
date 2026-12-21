import assert from "node:assert/strict";
import test from "node:test";
import {readFileSync} from "node:fs";
import {completionParts, corrections, formatPaste, ingredientRows, pantry, suggest, thumbnailPosition} from "../static/ingredients.js";

test("delete one ingredient by position, including duplicates and wrapped lines", () => {
  function remove(text, index) {
    const {start, end} = ingredientRows(text)[index];
    return text.slice(0, start) + text.slice(end);
  }
  const long = "3 tbsp unsalted butter, melted and cooled to room temperature";
  const text = `milk\n\n${long}\nmilk\neggs`;
  assert.equal(remove(text, 0), `\n${long}\nmilk\neggs`);
  assert.equal(remove(text, 2), "milk\n\nmilk\neggs");
  assert.equal(remove(text, 3), `milk\n\n${long}\neggs`);
  assert.equal(remove(text, 4), `milk\n\n${long}\nmilk`);
  assert.equal(remove("eggs", 0), "");
});

test("olive oil comes first and bold text shows the suggested additions", () => {
  const line = "2 tbsp olive oi";
  const options = suggest(line, line.length, pantry);
  assert.equal(options[0].name, "olive oil");
  assert.equal(options[0].start, 7);
  assert.ok(options.some(item => item.name === "extra virgin olive oil"));
  assert.deepEqual(completionParts("olive oil", "Olive oi"), ["", "olive oi", "l"]);
  assert.deepEqual(completionParts("pure olive oil", "olive oi"), ["pure ", "olive oi", "l"]);
  assert.deepEqual(completionParts("all-purpose flour", "all p"), ["", "all-p", "urpose flour"]);
  assert.deepEqual(completionParts("flour", "floru"), ["flour", "", ""]);
});

test("pantry thumbnails use a local tile or fall back to a search icon", () => {
  assert.equal(thumbnailPosition("olive oil"), "0% 1.8%");
  assert.equal(thumbnailPosition("extra virgin olive oil"), thumbnailPosition("olive oil"));
  assert.equal(thumbnailPosition("soy sauce"), "100% 100%");
  assert.equal(thumbnailPosition("unknown"), null);
});

test("paste lists without breaking preparation notes", () => {
  assert.equal(formatPaste("• 2 eggs\r\n\r\n ▢ 1 cup flour"), "2 eggs\n1 cup flour");
  assert.equal(formatPaste("milk, eggs, 1 onion, diced; butter"), "milk\neggs\n1 onion, diced\nbutter");
  assert.equal(formatPaste("1 egg, beaten\n2 oz cheese, grated"), "1 egg, beaten\n2 oz cheese, grated");
});

test("paste pineapple chicken without Markdown or section headings and keep the notes", () => {
  const text = readFileSync(new URL("./fixtures/pineapple-chicken.md", import.meta.url), "utf8");
  const lines = formatPaste(text).split("\n");
  assert.equal(lines.length, 19);
  assert.equal(lines[0], "1 pound boneless skinless chicken breast or thighs (cut into 1-inch/2.5 cm pieces)");
  assert.equal(lines[4], "2 teaspoons soy sauce (or oyster sauce)");
  assert.equal(lines[18], "1 tablespoon cornstarch (mixed with 1 tablespoon water)");
  assert.doesNotMatch(lines.join("\n"), /https?:|[\[\]▢#]/);
  assert.equal(formatPaste("# Cake\n## Ingredients\n### Batter\n1 cup [milk](/milk)\n## Method\nMix."), "1 cup milk");
});

test("remove copied checkboxes and recipe controls, including inline squares", () => {
  const text = "▢️\u200b2 tbsp neutral oil ▢\u00a01 egg\n- [x] 1–2 tsp salt\n✅Milk\n1x 2x 3x\n☐";
  assert.equal(formatPaste(text), "2 tbsp neutral oil\n1 egg\n1–2 tsp salt\nMilk");
  assert.equal(formatPaste("▪ ▢ □ ☑️ 🔲"), "");
});

test("complete the current phrase while preserving quantities and surrounding lines", () => {
  const text = "milk\n2 cups all-p\n1 egg";
  const [choice] = suggest(text, text.indexOf("p\n") + 1, pantry);
  assert.equal(text.slice(0, choice.start) + choice.name + text.slice(choice.end),
    "milk\n2 cups all-purpose flour\n1 egg");
  assert.deepEqual(suggest("1 cup milk", 10, pantry), []);
  assert.deepEqual(suggest("onion, diced", 12, pantry), []);
});

test("suggest spelling fixes without requiring a perfect prefix", () => {
  for (const [word, expected] of [["garilc", "garlic"], ["brocoli", "broccoli"],
    ["flourr", "flour"], ["spageti", "spaghetti"], ["peant butter", "peanut butter"]]) {
    assert.equal(suggest(word, word.length, pantry)[0].name, expected);
  }
});

test("find typos throughout pasted text and preserve quantities", () => {
  const text = "2 cups floru\n1 clove garilc, minced\nmilk";
  const fixed = corrections(text, pantry).reverse().reduce((result, match) =>
    result.slice(0, match.start) + match.name + result.slice(match.end), text);
  assert.equal(fixed, "2 cups flour\n1 clove garlic, minced\nmilk");
});
