// Keep product snapshots in the browser. The server only needs search terms
// to skip work after parsing the edited recipe with the current merge setting.
export function listCache(list) {
  if (!list?.store || !list.zip) return null;
  const results = new Map();
  for (const item of list.items) {
    if (!item.query || item.problem || !Array.isArray(item.choices)) continue;
    if (!results.has(item.query)) results.set(item.query, []);
    results.get(item.query).push(item);
  }
  if (!results.size) return null;
  return {
    request: {zip: list.zip, store: list.store, queries: [...results.keys()]},
    restore(trip) {
      if (trip.zip !== list.zip || trip.store !== list.store) return;
      const used = new Set();
      for (const item of trip.items) {
        const options = results.get(item.query);
        if (!options) continue;
        // Two rows for the same query may have different selections or checks.
        const same = options.find(old => old.raw === item.raw && !used.has(old));
        const previous = same || options[0];
        item.choices = previous.choices;
        item.matched = previous.matched;
        item.index = previous.index ?? (previous.matched ? 0 : -1);
        // Keep the freshly parsed need, label and sources. A changed amount
        // needs a new quantity estimate and should be checked off again.
        if (same) {
          used.add(same);
          item.checked = !!same.checked;
          if (same.buyMilli != null) item.buyMilli = same.buyMilli;
        }
      }
    }
  };
}
