// node --test tests/web/table.test.js
"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { columns, strongest, cellText, arrange, toCsv, csvName, flagText, rejectedText, clockText, radioRows, radioColumns } = require("../../ble_tracker/page/table.js");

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

test("csv: numbers bare, names kept from running as formulas, times in UTC", () => {
  const view = { ts: 1798462246, radios: { mast1: { type: "mast" }, p: { type: "proxy" } }, north: [] };
  view.devices = [{ address: "02:00:00:00:00:01", name: '=1+1,"x"', kind: "static", random: true,
    last_heard: 1798462245.6, radios: { p: -60.5 }, masts: { mast1: { bearing: 90, spread: 12 } } }];
  const lines = toCsv(view, columns(view), view.devices).split("\r\n");
  assert.strictEqual(lines[0], "Address,Name,Address kind,mast1 bearing,mast1 bearing spread," +
    "mast1 S0,mast1 S1,mast1 S2,p,Strongest radio,Strongest RSSI,Last heard (UTC)");
  assert.strictEqual(lines[1],
    '02:00:00:00:00:01,"\'=1+1,""x""",static,90,12,,,,-60.5,p,-60.5,2026-12-28T12:50:46Z');
  assert.strictEqual(csvName(view.ts), "ble-tracker-20261228-125046Z.csv");
});

test("name flags: a column only when a device has one, in words", () => {
  assert.ok(!cols.some((c) => c.id === "flags"));
  const flagged = { ...view, devices: [{ ...view.devices[0], flags: 5 }, view.devices[1]] };
  const column = columns(flagged).find((c) => c.id === "flags");
  assert.strictEqual(cellText(column, flagged.devices[0]), "cut short, cleaned here");
  assert.strictEqual(cellText(column, flagged.devices[1]), "");
  assert.strictEqual(flagText(10), "bad characters, unknown 0x8");
});

test("rejected messages", () => {
  assert.strictEqual(rejectedText(0, {}), "");
  assert.strictEqual(rejectedText(1, {}), "1 message rejected.");
  assert.strictEqual(rejectedText(9, { a: 2, b: 7 }), "9 messages rejected (b 7, a 2).");
});

test("radios with their clock off", () => {
  assert.strictEqual(clockText({}), "");
  assert.strictEqual(clockText({ a: [2, -7.4], b: [9, 402] }), "Clock off: b 9, up to +402 s; a 2, up to -7 s.");
});

test("radios tab: every radio heard from, refused or not", () => {
  const seen = { ts: 100, max_clock_skew_s: 5, radios: { proxy_a: { type: "proxy", online: true, rate: 2 } },
    accounts: { proxy_b: { accepted: 0, refused: 4, reasons: { "not JSON": 4 }, offset: { mean: null },
      last_refused: 90, last_reason: "not JSON" }, proxy_a: { accepted: 3, refused: 1, reasons: {}, offset: { mean: -0.5 } } } };
  const [a, b] = radioRows(seen);
  const cell = (id, row) => cellText(radioColumns(seen).find((c) => c.id === id), row);
  assert.deepStrictEqual([a.name, a.share, b.name, b.share], ["proxy_a", 25, "proxy_b", 100]);
  assert.strictEqual(cell("offset:mean", a), "-0.5");
  assert.strictEqual(cell("offset:mean", b), "");
  assert.strictEqual(cell("state", b), "");
  assert.strictEqual(cell("last_refused", b), "10 s ago, not JSON");
});

test("maker and type: Home Assistant's first, else the advertisement's", () => {
  const d = { ...view.devices[0], adv: { maker: "Apple, Inc.", type: "" } };
  const cs = columns({ ...view, devices: [d] });
  const text = (id, device) => cellText(cs.find((c) => c.id === id), device);
  assert.strictEqual(text("maker", d), "Apple, Inc.");
  assert.strictEqual(text("type", d), "");
  const own = { ...d, ha_device: { manufacturer: "Acme", model: "D1" } };
  assert.strictEqual(text("maker", own), "Acme");
  assert.strictEqual(text("type", own), "D1");
});
