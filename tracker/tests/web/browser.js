// The live table in a real browser, below a path of its own as under Home Assistant's ingress.
//   NODE_PATH=<folder with playwright> node tests/web/browser.js [screenshot folder]
"use strict";
const assert = require("node:assert");
const path = require("node:path");
const { spawn } = require("node:child_process");
const { chromium } = require("playwright");

const PREFIX = "/api/hassio_ingress/made-up-token/";
const HOSTILE = '<img src=x onerror="alert(1)">';
const shots = process.argv[2];

async function serve(...args) {
  const child = spawn("python3", [path.join(__dirname, "serve_sample.py"), ...args],
    { stdio: ["pipe", "pipe", "inherit"] });
  const port = await new Promise((resolve, reject) => {
    child.stdout.once("data", (d) => resolve(Number(d)));
    child.once("exit", (code) => reject(new Error("server exited " + code)));
  });
  return { port, stop: () => child.stdin.end() };
}

// Only requests below the prefix are answered; anything else is a fault in the page
async function open(browser, port, problems, scheme) {
  const page = await browser.newPage({ viewport: { width: 1600, height: 700 }, colorScheme: scheme });
  const origin = `http://127.0.0.1:${port}`;
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.origin !== origin || !url.pathname.startsWith(PREFIX)) {
      problems.push("left the ingress path: " + url.href);
      return route.abort();
    }
    try {
      const response = await route.fetch({ url: origin + "/" + url.pathname.slice(PREFIX.length) + url.search });
      await route.fulfill({ response });
    } catch (e) {
      await route.abort("connectionrefused").catch(() => {});   // the server has been stopped
    }
  });
  page.on("console", (m) => { if (m.type() === "error" || m.type() === "warning") problems.push(m.text()); });
  page.on("pageerror", (e) => problems.push(e.message));
  await page.goto(origin + PREFIX);
  return page;
}

const column = async (page, label) => {
  const heads = await page.locator("#head th").allTextContents();
  const i = heads.findIndex((h) => h.replace(/ [\u25b2\u25bc]$/, "") === label);
  assert.ok(i >= 0, `no column ${label} in ${heads}`);
  return page.locator(`#rows tr td:nth-child(${i + 1})`).allTextContents();
};
const header = (page, label) => page.locator("#head button", { hasText: new RegExp(`^${label}( [\u25b2\u25bc])?$`) });

async function main() {
  const browser = await chromium.launch();
  const problems = [];
  let server = await serve();
  try {
    const page = await open(browser, server.port, problems, "light");
    await page.locator("#rows tr").first().waitFor();
    const count = await page.locator("#rows tr").count();
    assert.ok(count >= 7, "rows: " + count);
    assert.strictEqual(await page.locator("#count").textContent(), `${count} devices`);
    assert.strictEqual(await page.locator("#radios li.online").count(), 6);
    assert.match(await page.locator("#radios").textContent(), /mast1 online, [\d.]+\/s/);
    assert.ok((await column(page, "mast1 bearing")).some((t) => /^\d+\u00b0 \u00b1\d+$/.test(t)));
    console.log("ok table and radios");

    // Home Assistant's columns: the heading says so on a line of its own
    for (const [name, value] of [["Area", "Shed"], ["Device ID", "0123456789abcdef"]]) {
      const label = "Home Assistant\n" + name;
      assert.ok((await column(page, label)).includes(value), name);
      const lines = await page.locator("#head button", { hasText: name }).evaluate(
        (e) => Math.round(e.getBoundingClientRect().height / parseFloat(getComputedStyle(e).lineHeight)));
      assert.strictEqual(lines, 2, name + ": lines in the heading");
    }
    console.log("ok Home Assistant headings");

    assert.ok((await column(page, "Maker")).includes("Apple, Inc."));
    assert.ok((await column(page, "Type")).includes("Door sensor"));
    console.log("ok maker and type");

    // Hostile name: shown as text, makes no element, runs nothing
    assert.ok((await column(page, "Name")).includes(HOSTILE));
    assert.strictEqual(await page.locator("img").count(), 0);
    await page.click("#tab-radios");
    assert.strictEqual(await page.locator("#radio-rows tr").count(), 6);
    assert.strictEqual(await page.locator("#radio-rows tr.flagged").count(), 1);
    assert.ok((await page.locator("#radio-rows tr.flagged").textContent()).includes("not JSON: 1"));
    assert.strictEqual(await page.locator("#devices-page").isVisible(), false);
    if (shots) await page.screenshot({ path: path.join(shots, "radios.png") });
    await page.click("#tab-devices");
    assert.deepStrictEqual((await column(page, "Name flags")).filter(Boolean), ["cut short"]);
    assert.strictEqual(await page.locator("#rows tr.flagged").count(), 1);
    assert.strictEqual(await page.locator("#notice").textContent(), "1 message rejected (proxy_a 1).");
    console.log("ok hostile name");

    for (const label of ["Address", "Name", "mast1 S0", "proxy_a", "Strongest", "Last heard"]) {
      await header(page, label).click();
      const first = await column(page, label);
      await header(page, label).click();
      const second = await column(page, label);
      const filled = (list) => list.filter((t) => t !== "");
      assert.deepStrictEqual(second.slice(filled(second).length).filter(Boolean), [], label + ": blanks last");
      assert.notDeepStrictEqual(filled(first), filled(second), label + ": order changes");
    }
    await header(page, "proxy_a").click();
    const rssi = (await column(page, "proxy_a")).filter(Boolean).map(Number);
    assert.deepStrictEqual(rssi, [...rssi].sort((a, b) => b - a));
    console.log("ok sorting");

    await page.fill("#filter", "SENSOR_");
    assert.deepStrictEqual(await column(page, "Name"), ["sensor_shed"]);
    assert.strictEqual(await page.locator("#count").textContent(), `1 of ${count} devices`);
    await page.fill("#filter", "02:00:00:00:00:ff");
    assert.strictEqual(await page.locator("#rows tr").count(), 1);
    await page.fill("#filter", "");
    assert.strictEqual(await page.locator("#rows tr").count(), count);
    console.log("ok filtering");

    // The rows are kept through a refresh, so that selecting an address to copy works
    await page.locator("#rows tr").first().evaluate((tr) => { tr.dataset.kept = "1"; });
    await page.waitForTimeout(2500);
    assert.strictEqual(await page.locator("#rows tr[data-kept]").count(), 1);
    console.log("ok refresh keeps rows");

    const record = page.locator("#record");
    assert.strictEqual(await record.textContent(), "Start recording");
    page.once("dialog", (d) => d.dismiss());
    await record.click();
    await page.waitForTimeout(1500);
    assert.strictEqual(await record.textContent(), "Start recording");
    page.once("dialog", (d) => { assert.match(d.message(), /every device/); d.accept(); });
    await record.click();
    await page.locator("#record", { hasText: "Stop recording" }).waitFor();
    await record.click();
    await page.locator("#record", { hasText: "Start recording" }).waitFor();
    console.log("ok record start and stop");

    // Paused: nothing is asked for or redrawn; the CSV is the filtered table
    const asked = [];
    page.on("request", (r) => { if (r.url().endsWith("api/state")) asked.push(r.url()); });
    await page.click("#pause");
    assert.strictEqual(await page.locator("#pause").textContent(), "\u25b6 Play");
    assert.match(await page.locator("#count").textContent(), /Paused at /);
    asked.length = 0;
    await page.waitForTimeout(2500);
    assert.strictEqual(asked.length, 0);
    page.once("dialog", (d) => d.accept());
    await record.click();
    await page.locator("#record", { hasText: "Stop recording" }).waitFor();
    await record.click();
    await page.locator("#record", { hasText: "Start recording" }).waitFor();
    console.log("ok pause stops refreshing");

    await page.fill("#filter", "sensor_");
    const [download] = await Promise.all([page.waitForEvent("download"), page.click("#export")]);
    assert.match(download.suggestedFilename(), /^ble-tracker-\d{8}-\d{6}Z\.csv$/);
    const csv = require("node:fs").readFileSync(await download.path(), "utf8").split("\r\n");
    assert.ok(csv[0].startsWith("\ufeffAddress,Name,Address kind,Home Assistant Area,Home Assistant Device ID,Maker,Type,"), csv[0]);
    assert.strictEqual(csv.length, 3);
    assert.ok(csv[1].includes(",sensor_shed,"), csv[1]);
    await page.fill("#filter", "");
    console.log("ok export to CSV");

    const above = await page.locator("#export").boundingBox();
    const below = await record.boundingBox();
    const left = await page.locator("#pause").boundingBox();
    assert.ok(above.y < below.y && left.x < above.x && Math.abs(left.y - above.y) < 2, "button places");
    await page.click("#pause");
    await page.waitForTimeout(1500);
    assert.ok(asked.length >= 1);
    assert.doesNotMatch(await page.locator("#count").textContent(), /Paused/);
    console.log("ok play resumes");

    if (shots) await page.screenshot({ path: path.join(shots, "table-light.png") });
    if (shots) {
      const dark = await open(browser, server.port, problems, "dark");
      await dark.locator("#rows tr").first().waitFor();
      await dark.screenshot({ path: path.join(shots, "table-dark.png") });
    }
    assert.deepStrictEqual(problems, []);
    console.log("ok nothing left the ingress path, no console errors");

    server.stop();
    await page.locator("#notice", { hasText: "No answer from the app." }).waitFor({ timeout: 15000 });
    console.log("ok says when the app is gone");

    server = await serve("--off");
    const off = await open(browser, server.port, [], "light");
    await off.locator("#radio-rows tr").first().waitFor();
    assert.strictEqual(await off.locator("#radio-rows tr").count(), 6);
    assert.match(await off.locator("#notice").textContent(), /device table is turned off/);
    for (const hidden of ["#tab-devices", "#devices-page", "#filter", "#export", "#record"]) {
      assert.strictEqual(await off.locator(hidden).isVisible(), false, hidden);
    }
    assert.strictEqual(await off.locator("#rows tr").count(), 0);
    assert.ok(!(await off.content()).includes("02:00:00"));
    console.log("ok turned off");
  } finally {
    server.stop();
    await browser.close();
  }
}

main().catch((e) => { console.error(e); process.exit(1); });
