// Keep completion local. Typing or pasting never sends a recipe to TheMealDB.
export const pantry = [
  "all-purpose flour", "flour", "bread flour", "whole wheat flour", "baking soda",
  "baking powder", "sugar", "brown sugar", "powdered sugar", "vanilla extract",
  "cinnamon", "chocolate chips", "honey", "maple syrup", "eggs", "egg", "milk",
  "whole milk", "buttermilk", "butter", "unsalted butter", "peanut butter",
  "cheese", "cream cheese", "cheddar cheese", "mozzarella", "parmesan",
  "sour cream", "heavy cream", "yogurt", "greek yogurt", "bread", "rice", "pasta",
  "spaghetti", "chicken", "chicken breast", "chicken breasts", "chicken broth",
  "ground beef", "ground turkey", "bacon", "salmon", "olive oil", "vegetable oil",
  "neutral oil", "cooking oil", "granulated sugar", "ground black pepper",
  "salt", "pepper", "black pepper", "garlic", "garlic powder", "onion", "onions",
  "tomato", "tomatoes", "diced tomatoes", "tomato sauce", "tomato paste", "spinach",
  "broccoli", "carrots", "carrot", "potatoes", "bell pepper", "zucchini", "lettuce",
  "cilantro", "parsley", "basil", "lemon", "lime", "apple", "apples", "bananas",
  "strawberries", "blueberries", "green onions", "black beans", "corn", "water"
];

export function formatPaste(text) {
  // Keep in step with clean_lines in ingredients.py for non-browser clients.
  const controls = /^(?:(?:\d+[x×]\s*)+|us customary|metric|cook mode|scale)$/i;
  const lines = text.replace(/[\u200b\u200c\u200d\ufeff\ufe0e\ufe0f]/g, "")
    .split(/[\r\n\u2028\u2029•▪▫●○◦‣☐☑☒□▢■◻◼⬜⬛✓✔✅🔲🔳]|\[[ \txX✓]*\]/u)
    .map(line => line.replace(/^(?:[\s*–—-]|\d+[.)]\s+)+/, "").trim())
    .filter(line => line && !controls.test(line));
  // Don't treat preparation notes like "onion, finely diced" as groceries.
  if (lines.length === 1 && !/[()]/.test(lines[0])) {
    const note = /^(?:finely|roughly|thinly|freshly|to|as|for|plus|chopped|diced|minced|sliced|grated|shredded|cubed|peeled|melted|softened|optional|divided|drained|rinsed|crushed|beaten|packed|cut|halved|sifted|room temperature)\b/i;
    return lines[0].replace(/[,;]\s*(?=\S)/g, (separator, index, line) =>
      separator.startsWith(",") && note.test(line.slice(index + separator.length)) ? ", " : "\n");
  }
  return lines.join("\n");
}

const normalize = text => text.toLowerCase().replace(/[-\s]+/g, " ").trim();

// One edit for short words, up to two for longer names like "spaghetti".
function close(a, b, budget = a.length >= 7 ? 2 : 1) {
  if (budget === 0) return a === b;
  if (Math.abs(a.length - b.length) > budget) return false;
  let i = 0;
  while (i < a.length && a[i] === b[i]) i++;
  if (i === a.length || i === b.length) return true;
  return close(a.slice(i + 1), b.slice(i + 1), budget - 1) ||
    close(a.slice(i), b.slice(i + 1), budget - 1) ||
    close(a.slice(i + 1), b.slice(i), budget - 1) ||
    (a[i] === b[i + 1] && b[i] === a[i + 1] && close(a.slice(i + 2), b.slice(i + 2), budget - 1));
}

export function suggest(text, cursor, names) {
  const start = text.lastIndexOf("\n", cursor - 1) + 1;
  const before = text.slice(start, cursor);
  const words = [...before.matchAll(/[a-zÀ-ž'-]+/gi)].slice(-5);
  if (!words.length || before.includes(",") || !/[a-zÀ-ž]$/i.test(before)) return [];
  const end = cursor + text.slice(cursor).match(/^[a-zÀ-ž'-]*/i)[0].length;
  for (const word of words) {
    const fragment = normalize(before.slice(word.index));
    if (fragment.length < 2) continue;
    const matches = [];
    for (const name of names) {
      const key = normalize(name);
      if (key === fragment && cursor === end) return [];
      if (key.startsWith(fragment)) matches.push({name, score: 0});
      else if (fragment.length >= 3 && close(fragment, key)) matches.push({name, score: 1});
      else if (key.includes(" " + fragment)) matches.push({name, score: 2});
    }
    if (matches.length) {
      return matches.sort((a,b) => a.score - b.score || a.name.length - b.name.length)
        .slice(0, 5).map(match => ({...match, start: start + word.index, end}));
    }
  }
  return [];
}

// Check ingredient words across a paste, leaving amounts and prep notes intact.
export function corrections(text, names) {
  const vocabulary = new Set(names.flatMap(name => normalize(name).split(" ")));
  const candidates = names.filter(name => /^[a-z]{4,}$/.test(name));
  const fixes = [];
  for (const line of text.matchAll(/^[^,\n]+/gm)) {
    for (const word of line[0].matchAll(/\b[a-z]{4,}\b/gi)) {
      const key = normalize(word[0]);
      if (vocabulary.has(key) || (key.endsWith("s") && vocabulary.has(key.slice(0,-1)))) continue;
      const options = candidates.filter(name => close(key, name, 1));
      if (options.length !== 1) continue;
      const start = line.index + word.index;
      fixes.push({name: options[0], original: word[0], start, end: start + word[0].length});
      if (fixes.length === 4) return fixes;
    }
  }
  return fixes;
}
