import assert from "node:assert/strict";
import test from "node:test";
import {corrections, formatPaste, pantry, suggest} from "../static/ingredients.js";

test("paste lists without breaking preparation notes", () => {
  assert.equal(formatPaste("• 2 eggs\r\n\r\n ▢ 1 cup flour"), "2 eggs\n1 cup flour");
  assert.equal(formatPaste("milk, eggs, 1 onion, diced; butter"), "milk\neggs\n1 onion, diced\nbutter");
  assert.equal(formatPaste("1 egg, beaten\n2 oz cheese, grated"), "1 egg, beaten\n2 oz cheese, grated");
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
