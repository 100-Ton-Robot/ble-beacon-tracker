// Draws the table and asks the app for new data once a second. Names and addresses come off the air:
// they only ever go into textContent.
"use strict";

(() => {
  const $ = (id) => document.getElementById(id);
  const rows = new Map();   // address -> <tr>, kept so that a selection survives the refresh
  let view = null, sortId = "address", descending = false, drawn = "", answered = true;
  let paused = false, timer = null, polls = 0;
  let tab = "devices", radioSort = "radio", radioDown = false, radioDrawn = "";

  function text(el, value) {
    if (el.textContent !== value) el.textContent = value;
  }

  function drawRadios() {
    const list = $("radios");
    const items = Object.entries(view.radios || {}).sort(([a], [b]) => a.localeCompare(b)).map(([name, r]) => {
      const li = document.createElement("li");
      li.className = r.online ? "online" : "offline";
      li.title = r.type;
      const bdi = document.createElement("bdi");
      bdi.textContent = name;
      li.append(bdi, ` ${r.online ? "online" : "offline"}, ${r.rate}/s`);
      return li;
    });
    if (!items.length) {
      const li = document.createElement("li");
      li.textContent = "No radio heard yet";
      items.push(li);
    }
    list.replaceChildren(...items);
  }

  function drawHead(columns) {
    const key = JSON.stringify([columns.map((c) => [c.id, c.title]), sortId, descending]);
    if (key === drawn) return;
    drawn = key;
    $("head").replaceChildren(...columns.map((column) => {
      const th = document.createElement("th");
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = column.label + (column.id === sortId ? (descending ? " \u25bc" : " \u25b2") : "");
      button.title = column.title || "";
      button.dataset.id = column.id;
      button.addEventListener("click", () => {
        descending = column.id === sortId ? !descending : column.numeric && column.id !== "heard";
        sortId = column.id;
        draw();
        const again = $("head").querySelector(`[data-id="${CSS.escape(sortId)}"]`);
        if (again) again.focus();
      });
      th.append(button);
      if (column.id === sortId) th.setAttribute("aria-sort", descending ? "descending" : "ascending");
      return th;
    }));
  }

  // Every device that passes the filter, in the order shown
  function matches(columns) {
    const column = columns.find((c) => c.id === sortId) || columns[0];
    return arrange(view.devices || [], column, descending, $("filter").value);
  }

  function drawRows(columns) {
    const all = view.devices || [];
    const matching = matches(columns);
    const shown = matching.slice(0, LIMIT);
    const body = $("rows");
    const keep = new Set(shown.map((d) => d.address));
    for (const [address, tr] of rows) {
      if (!keep.has(address)) { tr.remove(); rows.delete(address); }
    }
    shown.forEach((device, i) => {
      let tr = rows.get(device.address);
      if (!tr) { tr = document.createElement("tr"); rows.set(device.address, tr); }
      while (tr.children.length > columns.length) tr.lastChild.remove();
      while (tr.children.length < columns.length) {
        const td = document.createElement("td");
        td.append(document.createElement("bdi"));
        tr.append(td);
      }
      columns.forEach((c, j) => {
        const td = tr.children[j];
        td.className = c.numeric ? "number" : "";
        text(td.firstChild, cellText(c, device));
      });
      tr.classList.toggle("flagged", Boolean(device.flags));
      if (body.children[i] !== tr) body.insertBefore(tr, body.children[i] || null);
    });
    let count = `${all.length} devices`;
    if (matching.length !== all.length) count = `${matching.length} of ${count}`;
    if (matching.length > shown.length) count += `, first ${shown.length} shown`;
    if (paused) count += `. Paused at ${new Date(view.ts * 1000).toLocaleTimeString()}`;
    text($("count"), count);
  }

  function drawNotice() {
    const notices = [];
    if (!answered) notices.push("No answer from the app.");
    else if (view && view.broker === false) notices.push("Not connected to the MQTT broker.");
    else if (view && !view.ts) notices.push("Starting\u2026");
    if (view && view.dropped) notices.push(`${view.dropped} readings left out: too many devices or radios.`);
    if (view && view.devices_off) notices.push("The device table is turned off (live_table: false).");
    const rejected = view && rejectedText(view.bad_messages, view.rejected);
    if (rejected) notices.push(rejected);
    const clock = view && clockText(view.clock_off);
    if (clock) notices.push(clock);
    text($("notice"), notices.join(" "));
    $("notice").hidden = !notices.length;
  }

  function drawAccounts() {
    const cols = radioColumns(view);
    const key = JSON.stringify([cols.map((c) => [c.label, c.title]), radioSort, radioDown]);
    if (key !== radioDrawn) {
      radioDrawn = key;
      $("radio-head").replaceChildren(...cols.map((column) => {
        const th = document.createElement("th");
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = column.label + (column.id === radioSort ? (radioDown ? " \u25bc" : " \u25b2") : "");
        button.title = column.title || "";
        button.addEventListener("click", () => {
          radioDown = column.id === radioSort ? !radioDown : Boolean(column.numeric);
          radioSort = column.id;
          draw();
        });
        th.append(button);
        return th;
      }));
    }
    const column = cols.find((c) => c.id === radioSort) || cols[0];
    const sorted = arrange(radioRows(view).map((r) => ({ ...r, address: r.name })), column, radioDown, "");
    $("radio-rows").replaceChildren(...sorted.map((radio) => {
      const tr = document.createElement("tr");
      tr.classList.toggle("flagged", radio.refused > 0);
      tr.append(...cols.map((c) => {
        const td = document.createElement("td");
        const bdi = document.createElement("bdi");
        td.className = c.numeric && !c.text ? "number" : "";
        bdi.textContent = cellText(c, radio);
        td.append(bdi);
        return td;
      }));
      return tr;
    }));
    text($("count"), `${sorted.length} radios, counted since the app started`
      + (paused ? `. Paused at ${new Date(view.ts * 1000).toLocaleTimeString()}` : ""));
  }

  function draw() {
    drawNotice();
    const off = Boolean(view && view.devices_off);      // live_table: false
    if (off) tab = "radios";
    $("tab-devices").hidden = off;
    const onRadios = tab === "radios";
    $("devices-page").hidden = onRadios;
    $("radios-page").hidden = !onRadios;
    $("filter").hidden = $("export").hidden = onRadios;
    for (const name of ["devices", "radios"]) $("tab-" + name).setAttribute("aria-pressed", String(tab === name));
    text($("pause"), paused ? "\u25b6 Play" : "\u23f8 Pause");
    $("pause").disabled = $("export").disabled = !view || !view.ts;
    if (!view || !view.ts) return;
    const cols = columns(view);
    drawRadios();
    if (onRadios) {
      drawAccounts();
    } else {
      drawHead(cols);
      drawRows(cols);
    }
    const button = $("record");
    button.hidden = !view.can_record;      // not sent with the live table off
    button.disabled = !answered;
    text(button, view.recording ? "Stop recording" : "Start recording");
    button.classList.toggle("on", view.recording);
  }

  async function poll() {
    const mine = ++polls;     // an answer that pause or a newer request has overtaken is dropped
    clearTimeout(timer);
    let got = null;
    try {
      const response = await fetch("api/state", { cache: "no-store", signal: AbortSignal.timeout(5000) });
      if (!response.ok) throw new Error(response.status);
      got = await response.json();
    } catch (e) {
      got = null;
    }
    if (mine !== polls) return;
    answered = got !== null;
    if (got) view = got;
    draw();
    timer = setTimeout(poll, 1000);
  }

  for (const name of ["devices", "radios"]) {
    $("tab-" + name).addEventListener("click", () => { tab = name; draw(); });
  }
  $("filter").addEventListener("input", draw);
  $("record").addEventListener("click", async () => {
    const command = view.recording ? "stop" : "start";
    if (command === "start" && !window.confirm(
      "A recording holds the address of every device in range. Start recording?")) return;
    $("record").disabled = true;    // the next answer says what happened
    try {
      const response = await fetch("api/record", { method: "POST", headers: { "X-BLE-Tracker": "1" }, body: command });
      if (paused && response.ok) {    // no refresh is coming to say what happened
        view.recording = command === "start";
        draw();
      }
    } catch (e) {
      answered = false;
      draw();
    }
  });
  $("pause").addEventListener("click", () => {
    paused = !paused;
    if (paused) {
      polls++;
      clearTimeout(timer);
    } else {
      poll();
    }
    draw();
  });
  $("export").addEventListener("click", () => {
    const cols = columns(view);
    const link = document.createElement("a");
    // the byte order mark tells Excel the file is UTF-8
    link.href = URL.createObjectURL(new Blob(["\ufeff", toCsv(view, cols, matches(cols))], { type: "text/csv" }));
    link.download = csvName(view.ts);
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 10000);
  });
  poll();
})();
