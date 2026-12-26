// Draws the table and asks the app for new data once a second. Names and addresses come off the air:
// they only ever go into textContent.
"use strict";

(() => {
  const $ = (id) => document.getElementById(id);
  const rows = new Map();   // address -> <tr>, kept so that a selection survives the refresh
  let view = null, sortId = "address", descending = false, drawn = "", answered = true;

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

  function drawRows(columns) {
    const column = columns.find((c) => c.id === sortId) || columns[0];
    const all = view.devices || [];
    const matching = arrange(all, column, descending, $("filter").value);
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
      if (body.children[i] !== tr) body.insertBefore(tr, body.children[i] || null);
    });
    let count = `${all.length} devices`;
    if (matching.length !== all.length) count = `${matching.length} of ${count}`;
    if (matching.length > shown.length) count += `, first ${shown.length} shown`;
    text($("count"), count);
  }

  function drawNotice() {
    const notices = [];
    if (!answered) notices.push("No answer from the app.");
    else if (view && view.broker === false) notices.push("Not connected to the MQTT broker.");
    else if (view && !view.ts) notices.push("Starting\u2026");
    if (view && view.dropped) notices.push(`${view.dropped} readings left out: too many devices or radios.`);
    text($("notice"), notices.join(" "));
    $("notice").hidden = !notices.length;
  }

  function draw() {
    drawNotice();
    if (!view || !view.ts) return;
    const cols = columns(view);
    drawRadios();
    drawHead(cols);
    drawRows(cols);
    const button = $("record");
    button.hidden = !view.can_record;
    button.disabled = !answered;
    text(button, view.recording ? "Stop recording" : "Start recording");
    button.classList.toggle("on", view.recording);
  }

  async function poll() {
    try {
      const response = await fetch("api/state", { cache: "no-store", signal: AbortSignal.timeout(5000) });
      if (!response.ok) throw new Error(response.status);
      view = await response.json();
      answered = true;
    } catch (e) {
      answered = false;
    }
    draw();
    setTimeout(poll, 1000);
  }

  $("filter").addEventListener("input", draw);
  $("record").addEventListener("click", async () => {
    const command = view.recording ? "stop" : "start";
    if (command === "start" && !window.confirm(
      "A recording holds the address of every device in range. Start recording?")) return;
    $("record").disabled = true;    // the next answer says what happened
    try {
      await fetch("api/record", { method: "POST", headers: { "X-BLE-Tracker": "1" }, body: command });
    } catch (e) {
      answered = false;
      draw();
    }
  });
  poll();
})();
