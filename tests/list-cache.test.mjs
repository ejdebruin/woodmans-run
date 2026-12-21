import assert from "node:assert/strict";
import test from "node:test";
import {listCache} from "../static/list-cache.js";
import {estimate} from "../static/pricing.js";

const store = {zip:"53704", store:"Madison"};
const choices = [
  {name:"Apples", price:{unit:"lb", cents:179}},
  {name:"Gala apples", price:{unit:"lb", cents:199}, aisle:"1", shelf:"A2", image:"apple.jpg"}
];
const apples = {raw:"1 lb apples", query:"apples", choices, matched:true, index:1,
  checked:true, buyMilli:2000, need:{amount:1, unit:"lb"}};

test("send only reusable query names, retry failures, and keep duplicate rows independent", () => {
  const other = {...apples, raw:"4 lb apples", index:0, checked:false, buyMilli:4000};
  const list = {...store, items:[apples, other, {query:"milk", problem:"Search unavailable"},
    {query:"rice"}, {query:"salt", choices:[], index:-1}]};
  const cache = listCache(list);
  assert.deepEqual(cache.request, {...store, queries:["apples", "salt"]});
  const trip = {...store, items:[other, apples, apples, {raw:"milk", query:"milk"}]
    .map(({raw, query}) => ({raw, query}))};
  cache.restore(trip);
  const [first, second, extra, milk] = trip.items;
  assert.equal(first.index, 0);
  assert.equal(first.buyMilli, 4000);
  assert.equal(second.index, 1);
  assert.equal(second.checked, true);
  assert.equal(second.buyMilli, 2000);
  assert.deepEqual(second.choices, choices);
  assert.ok(!extra.checked && !extra.buyMilli);
  assert.equal(milk.choices, undefined);
  assert.equal(estimate(trip.items).cart, "$3.98");
});

test("quantity edits reuse products and recalculate estimates from the new recipe", () => {
  const cache = listCache({...store, items:[apples]});
  const item = {raw:"3 lb apples", query:"apples", need:{amount:3, unit:"lb"}};
  cache.restore({...store, items:[item]});
  assert.equal(item.index, 1);
  assert.equal(estimate([item]).total, "$5.97");
  assert.ok(!item.checked && !item.buyMilli);
  assert.equal(apples.buyMilli, 2000);
});

test("never reuse products for another ZIP or a different branch", () => {
  const cache = listCache({...store, items:[apples]});
  for (const change of [{zip:"53711"}, {store:"Other"}]) {
    const item = {raw:apples.raw, query:apples.query};
    cache.restore({...store, ...change, items:[item]});
    assert.equal(item.choices, undefined);
  }
  assert.equal(listCache({...store, items:[{query:"garlic", problem:"Search unavailable"}]}), null);
});
