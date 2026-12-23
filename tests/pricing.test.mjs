import assert from "node:assert/strict";
import test from "node:test";
import {quote, estimate, productDetail} from "../static/pricing.js";

const flour = {price:{cents:199, originalCents:219, unit:"package", pack:{unit:"lb", amount:5}}};
const alternative = {price:{cents:499, unit:"package"}};
const chicken = {price:{cents:399, unit:"lb"}};

test("cream uses the equivalent cups for cartons and weight for pounds", () => {
  const quart = {size:"1 qt", price:{unit:"package", cents:499, originalCents:529}};
  const pint = {size:"1 pt", price:{unit:"package", cents:300, pack:{unit:"volume", amount:96}}};
  const item = {choices:[quart, pint], index:0, checked:true,
    need:{unit:"lb", amount:1260/453.59237, alternatives:[{unit:"volume", amount:252}]}};
  assert.equal(quote(item).milli, 2000);
  assert.equal(quote(item).original, "$10.58");
  assert.equal(productDetail(item, quart, quote(item)), "Buy 2 × 1 qt · $4.99 each");
  assert.equal(productDetail(item, quart, false), "Buy 2 × 1 qt");
  assert.equal(estimate([item]).total, "$9.98");
  assert.equal(estimate([item]).cart, "$9.98");
  assert.equal(quote(item, chicken).milli, 2778);
  item.buyMilli = 1000;
  assert.equal(quote(item).milli, 1000);
  assert.equal(quote(item, pint).milli, 3000);
  assert.equal(quote(item, pint).label, "$9.00");
});

test("round up compatible metric volumes and egg carton counts", () => {
  const quart = {size:"1 qt", price:{unit:"package", cents:499, pack:{unit:"volume", amount:192}}};
  assert.equal(quote({need:{unit:"metric volume", amount:1000}}, quart).milli, 2000);
  assert.equal(quote({need:{unit:"volume", amount:384}}, quart).milli, 2000);
  const eggs = {size:"6 ct", pack:{unit:"count", amount:6}};
  const item = {need:{unit:"lb", amount:0.77, alternatives:[{unit:"count", amount:7}]}};
  assert.equal(productDetail(item, eggs, null), "Buy 2 × 6 ct");
  eggs.price = {unit:"package", cents:185, pack:eggs.pack};
  assert.equal(quote(item, eggs).label, "$3.70");
});

test("list total follows selection, cart follows checkmarks, both use integer cents", () => {
  const item = {choices:[flour, alternative], index:0};
  assert.equal(quote(item).original, "$2.19");
  assert.deepEqual(estimate([item]), {total:"$1.99", cart:"$0.00", note:""});
  item.index = 1;
  item.checked = true;
  assert.deepEqual(estimate([item]), {total:"$4.99", cart:"$4.99", note:""});
  item.buyMilli = 2000;
  assert.equal(estimate([item]).total, "$9.98");
  assert.equal(quote(item, flour).label, "$1.99");
});

test("per-pound items need weight, prices round once per line", () => {
  const meat = {choices:[chicken], index:0};
  assert.equal(quote(meat).label, "$3.99/lb");
  assert.equal(estimate([meat]).total, "—");
  assert.match(estimate([meat]).note, /missing weight/);
  meat.need = {unit:"lb", amount:1.5};
  assert.equal(estimate([meat]).total, "$5.99");
  meat.buyMilli = 2500;
  assert.equal(estimate([meat]).total, "$9.98");
});

test("use compatible package sizes and avoid converting volume to weight", () => {
  const item = {choices:[flour], index:0, need:{unit:"lb", amount:6}};
  assert.equal(quote(item).label, "$3.98");
  item.need = {unit:"volume", amount:144};
  assert.equal(quote(item).label, "$1.99");
  const banana = {price:{cents:24, estimated:true, individual:true, unit:"each"}};
  assert.equal(quote({need:{unit:"count", amount:3}}, banana).label, "≈ $0.72");
});

test("unmatched products and saved lists without prices don't count as free", () => {
  const old = {choices:[{name:"Milk"}], index:0};
  const unmatched = {choices:[flour], index:-1};
  assert.equal(estimate([old, unmatched]).total, "—");
  const totals = estimate([old, unmatched, {choices:[flour], index:0}]);
  assert.equal(totals.total, "$1.99");
  assert.match(totals.note, /2 without a price/);
});
