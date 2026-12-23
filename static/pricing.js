// Product snapshots stay with the choices. Only the selected choice contributes.
const currency = new Intl.NumberFormat("en-US", {style: "currency", currency: "USD"});
export const money = cents => currency.format(cents / 100);
export const selected = item => item.choices?.[item.index];

// Old snapshots stored metric volumes as ml and missed abbreviated quarts/pints.
function comparable(measure) {
  if (!Number.isFinite(measure?.amount) || measure.amount <= 0) return null;
  return measure.unit === "metric volume" ? {unit:"volume", amount:measure.amount / 4.92892159375} : measure;
}

function packageSize(product) {
  const pack = comparable(product.price?.pack ?? product.pack);
  if (pack) return pack;
  const old = product.size?.match(/^(\d+(?:\.\d+)?)\s*(qt|pt)s?\.?$/i);
  if (old && +old[1] > 0) return {unit:"volume", amount:+old[1] * (old[2].toLowerCase() === "qt" ? 192 : 96)};
}

function purchase(item, product) {
  const price = product.price;
  if (product === selected(item) && Number.isInteger(item.buyMilli) && item.buyMilli > 0 && item.buyMilli <= 999000 &&
      (price?.unit === "lb" || item.buyMilli % 1000 === 0)) return item.buyMilli;
  const alternatives = Array.isArray(item.need?.alternatives) ? item.need.alternatives : [];
  const needs = [item.need, ...alternatives].map(comparable);
  const amount = unit => needs.find(need => need?.unit === unit)?.amount;
  if (price?.unit === "lb") {
    const pounds = amount("lb");
    return pounds ? Math.max(1, Math.round(pounds * 1000)) : null;
  }
  const pack = packageSize(product);
  let units = amount("package") || (price?.individual && amount("count")) || 1;
  if (pack && amount(pack.unit)) {
    units = amount(pack.unit) / pack.amount;
  }
  // Avoid charging for a spare package due to floating-point conversion noise.
  units = Math.ceil(units - units * Number.EPSILON);
  return units <= 999 ? units * 1000 : null;
}

export function productDetail(item, product, cost) {
  const milli = cost ? cost.milli : purchase(item, product);
  if (product.price?.unit !== "lb" && milli > 1000) {
    const packs = product.size ? milli / 1000 + " × " + product.size : milli / 1000;
    return "Buy " + packs + (cost ? " · " + cost.rate + " each" : "");
  }
  return [product.size, cost?.detail].filter(Boolean).join(" · ");
}

export function quote(item, product = selected(item)) {
  const price = product?.price;
  if (!Number.isInteger(price?.cents) || price.cents < 0 || price.cents > 9999999) return null;
  const milli = purchase(item, product);
  const weight = price.unit === "lb";
  const rate = money(price.cents) + (weight ? "/lb" : "");
  const line = cents => Math.round(cents * milli / 1000);
  const cents = milli === null ? null : line(price.cents);
  const original = price.originalCents > price.cents ?
    money(milli === null ? price.originalCents : line(price.originalCents)) + (cents === null && weight ? "/lb" : "") : "";
  let detail = "";
  if (milli === null) detail = weight ? "Enter weight in Change" : "Set quantity in Change";
  else if (weight) detail = milli / 1000 + " lb × " + rate;
  return {cents, milli, original, weight, rate, detail,
    label: (price.estimated ? "≈ " : "") + (cents === null ? rate : money(cents))};
}

export function estimate(items) {
  let total = 0, cart = 0, priced = 0, weighed = 0;
  for (const item of items) {
    const q = quote(item);
    if (q?.cents == null) {
      if (q?.weight) weighed++;
      continue;
    }
    priced++;
    total += q.cents;
    if (item.checked) cart += q.cents;
  }
  const missing = items.length - priced - weighed;
  const skipped = [];
  if (weighed) skipped.push(weighed + " missing weight");
  if (missing) skipped.push(missing + " without a price");
  const note = skipped.length ? "Excluded " + skipped.join(" and ") + "." : "";
  return {total: priced ? money(total) : "—", cart: priced ? money(cart) : "—", note};
}
