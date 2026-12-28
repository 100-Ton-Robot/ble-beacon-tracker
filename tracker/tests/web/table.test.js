// node --test tests/web/table.test.js
"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { columns, strongest, cellText, arrange } = require("../../ble_tracker/page/table.js");

const view = {
  ts: 100,
  north: ["mast2"],
  radios: {
    proxy_10: { type: "proxy" }, proxy_2: { type: "proxy" }, mast1: { type: "mast" }, mast2: { type: "mast" },
  },
  devices: [
    { address: "AA:00:00:00:00:03", name: "Tag 10", last_heard: 97.6, radios: { proxy_2: -80 }, masts: {} },
    {
      address: "AA:00:00:00:00:01", name: "", last_heard: 100.2,
      radios: { "mast1/0": -60.5, "mast1/2": -71, proxy_10: -90 }, masts: { mast1: { bearing: 40, spread: 32 } },
    },
    { address: "AA:00:00:00:00:02", name: "tag 9", last_heard: 90, radios: { proxy_2: -50 }, masts: {} },
  ],
};
const cols = columns(view);
const col = (id) => cols.find((c) => c.id === id);
const order = (id, descending, query = "") =>
  arrange(view.devices, col(id), descending, query).map((d) => d.address.slice(-1)).join("");

test("columns: masts and their three sectors first, then proxies", () => {
  assert.deepStrictEqual(cols.map((c) => c.label), ["Address", "Name", "Address kind", "mast1 bearing", "mast2 bearing",
    "mast1 S0", "mast1 S1", "mast1 S2", "mast2 S0", "mast2 S1", "mast2 S2", "proxy_2", "proxy_10",
    "Strongest", "Last heard"]);
  assert.match(col("bearing:mast1").title, /from sector 0/);
  assert.match(col("bearing:mast2").title, /from north/);
});

test("cells", () => {
  const d = view.devices[1];
  assert.strictEqual(cellText(col("bearing:mast1"), d), "40\u00b0 \u00b132");
  assert.strictEqual(cellText(col("bearing:mast2"), d), "");
  assert.strictEqual(cellText(col("rssi:mast1/0"), d), "-60.5");
  assert.strictEqual(cellText(col("rssi:proxy_2"), d), "");
  assert.strictEqual(cellText(col("strongest"), d), "mast1 S0 -60.5");
  assert.strictEqual(cellText(col("heard"), d), "0 s");
  assert.strictEqual(cellText(col("name"), d), "");
  assert.strictEqual(strongest({ radios: {} }), null);
});

test("sorting: numbers as numbers, names naturally, no value last either way", () => {
  assert.strictEqual(order("address", false), "123");
  assert.strictEqual(order("address", true), "321");
  assert.strictEqual(order("name", false), "231");      // tag 9, Tag 10, none
  assert.strictEqual(order("name", true), "321");
  assert.strictEqual(order("rssi:proxy_2", false), "321");
  assert.strictEqual(order("rssi:proxy_2", true), "231");
  assert.strictEqual(order("strongest", true), "213");
  assert.strictEqual(order("heard", false), "132");
});

test("filtering by address or name, any case", () => {
  assert.strictEqual(order("address", false, "TAG"), "23");
  assert.strictEqual(order("address", false, " 00:01 "), "1");
  assert.strictEqual(order("address", false, "nothing"), "");
});

test("a radio called like an object's own property is just a radio", () => {
  const radios = { constructor: { type: "proxy" }, toString: { type: "mast" } };
  const odd = columns({ ts: 0, radios, devices: [] });
  const value = (id) => odd.find((x) => x.id === id).value({ radios: {}, masts: {} });
  assert.strictEqual(value("rssi:constructor"), null);
  assert.strictEqual(value("bearing:toString"), null);
});
