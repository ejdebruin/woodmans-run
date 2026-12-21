// Product snapshots stay with the choices. Only the selected choice contributes.
const currency = new Intl.NumberFormat("en-US", {style: "currency", currency: "USD"});
export const money = cents => currency.format(cents / 100);
export const selected = item => item.choices?.[item.index];

function purchase(item, price) {
  if (Number.isInteger(item.buyMilli) && item.buyMilli > 0 && item.buyMilli <= 999000 &&
      (price.unit === "lb" || item.buyMilli % 1000 === 0)) return item.buyMilli;
  const need = item.need;
  const known = Number.isFinite(need?.amount) && need.amount > 0;
  if (price.unit === "lb") {
    if (!known || need.unit !== "lb") return null;
    return Math.max(1, Math.round(need.amount * 1000));
  }
  let units = 1;
  if (known && price.pack?.unit === need.unit && Number.isFinite(price.pack?.amount) && price.pack.amount > 0) {
    units = Math.ceil(need.amount / price.pack.amount);
  } else if (known && (need.unit === "package" || (price.individual && need.unit === "count"))) {
    units = Math.ceil(need.amount);
  }
  return units <= 999 ? units * 1000 : null;
}

export function quote(item, product = selected(item)) {
  const price = product?.price;
  if (!Number.isInteger(price?.cents) || price.cents < 0 || price.cents > 9999999) return null;
  const milli = purchase(product === selected(item) ? item : {need:item.need}, price);
  const weight = price.unit === "lb";
  const rate = money(price.cents) + (weight ? "/lb" : "");
  const line = cents => Math.round(cents * milli / 1000);
  const cents = milli === null ? null : line(price.cents);
  const original = price.originalCents > price.cents ?
    money(milli === null ? price.originalCents : line(price.originalCents)) + (cents === null && weight ? "/lb" : "") : "";
  let detail = "";
  if (milli === null) detail = weight ? "Enter weight in Change" : "Set quantity in Change";
  else if (weight) detail = milli / 1000 + " lb × " + rate;
  else if (milli !== 1000) detail = milli / 1000 + " × " + rate;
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
