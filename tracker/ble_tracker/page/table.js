// What the table holds: columns, sorting and filtering. No DOM here, so node can test it.
"use strict";

const LIMIT = 500;  // rows drawn: a busy place has more, and the filter finds them

const byName = (a, b) => a.localeCompare(b, "en", { numeric: true });
const sectorLabel = (key) => key.replace(/\/([0-2])$/, " S$1");

// The view's radios -> the table's columns
function columns(view) {
  const radios = view.radios || {};
  const north = new Set(view.north || []);
  const names = Object.keys(radios).sort(byName);
  const masts = names.filter((n) => radios[n].type === "mast");
  const out = [
    { id: "address", label: "Address", value: (d) => d.address },
    { id: "name", label: "Name", value: (d) => (d.ha && d.ha.name) || d.name || null },
    { id: "kind", label: "Address kind", title: "Whether the address is likely to stay the same",
      value: (d) => d.kind || null },
  ];
  // only when Home Assistant's names are in use
  if ((view.devices || []).some((d) => d.ha)) {
    out.push({ id: "area", label: "Home Assistant\nArea", value: (d) => (d.ha && d.ha.area) || null });
    out.push({ id: "device", label: "Home Assistant\nDevice ID", value: (d) => (d.ha && d.ha.device_id) || null });
  }
  // hasOwn: a radio's name comes off the network and may be "constructor"
  const at = (object, key) => (Object.hasOwn(object, key) ? object[key] : null);
  for (const mast of masts) {
    const from = north.has(mast) ? "from north" : "from sector 0";
    out.push({
      id: "bearing:" + mast, label: mast + " bearing", title: "Degrees clockwise " + from, numeric: true,
      value: (d) => { const m = at(d.masts, mast); return m ? m.bearing : null; },
      text: (d) => { const m = at(d.masts, mast); return m ? m.bearing + "\u00b0 \u00b1" + m.spread : ""; },
    });
  }
  const keys = [];
  for (const mast of masts) for (const s of [0, 1, 2]) keys.push(mast + "/" + s);
  keys.push(...names.filter((n) => radios[n].type !== "mast"));
  for (const key of keys) {
    out.push({
      id: "rssi:" + key, label: sectorLabel(key), title: "Mean RSSI, dBm", numeric: true,
      value: (d) => at(d.radios, key),
    });
  }
  out.push({
    id: "strongest", label: "Strongest", title: "The radio or sector that hears it best", numeric: true,
    value: (d) => { const s = strongest(d); return s ? s[1] : null; },
    text: (d) => { const s = strongest(d); return s ? sectorLabel(s[0]) + " " + s[1] : ""; },
  });
  out.push({
    id: "heard", label: "Last heard", numeric: true,
    value: (d) => Math.max(0, Math.round(view.ts - d.last_heard)),
    text: (d) => Math.max(0, Math.round(view.ts - d.last_heard)) + " s",
  });
  return out;
}

// [radio key, dBm] of the strongest signal, or null
function strongest(d) {
  let best = null;
  for (const [key, rssi] of Object.entries(d.radios)) if (!best || rssi > best[1]) best = [key, rssi];
  return best;
}

function cellText(column, device) {
  if (column.text) return column.text(device);
  const v = column.value(device);
  return v === null ? "" : String(v);
}

// Devices matching `query` in address or name, sorted by `column`. No value sorts last either way.
function arrange(devices, column, descending, query) {
  const q = query.trim().toLowerCase();
  const out = devices.filter(
    (d) => !q || [d.address, d.name, d.ha && d.ha.name, d.ha && d.ha.area]
      .some((text) => text && text.toLowerCase().includes(q)));
  const way = descending ? -1 : 1;
  out.sort((a, b) => {
    const x = column.value(a), y = column.value(b);
    if (x === null || y === null) {
      if (x !== y) return x === null ? 1 : -1;
    } else {
      const c = column.numeric ? x - y : byName(x, y);
      if (c) return c * way;
    }
    return byName(a.address, b.address);
  });
  return out;
}

// A text field. Names come off the air, and a spreadsheet would run one that starts like a formula.
function csvText(value) {
  const safe = /^[=+\-@\t\r]/.test(value) ? "'" + value : value;
  return /[",\r\n]/.test(safe) ? '"' + safe.replaceAll('"', '""') + '"' : safe;
}

const utc = (ts) => new Date(Math.round(ts) * 1000).toISOString().replace(".000Z", "Z");

// The table as a CSV file: the given columns and devices, numbers without units
function toCsv(view, cols, devices) {
  const fields = cols.flatMap((c) => {
    if (c.id.startsWith("bearing:")) {
      const mast = (d) => (Object.hasOwn(d.masts, c.id.slice(8)) ? d.masts[c.id.slice(8)] : null);
      return [[c.label, c.value], [c.label + " spread", (d) => { const m = mast(d); return m ? m.spread : null; }]];
    }
    if (c.id === "strongest") {
      return [["Strongest radio", (d) => { const s = strongest(d); return s ? sectorLabel(s[0]) : null; }],
        ["Strongest RSSI", c.value]];
    }
    if (c.id === "heard") return [["Last heard (UTC)", (d) => utc(d.last_heard)]];
    return [[c.label.replace("\n", " "), c.value]];
  });
  const field = (v) => (v === null || v === undefined ? "" : typeof v === "number" ? String(v) : csvText(String(v)));
  const lines = [fields.map(([label]) => csvText(label)),
    ...devices.map((d) => fields.map(([, value]) => field(value(d))))];
  return lines.map((line) => line.join(",") + "\r\n").join("");
}

const csvName = (ts) => "ble-tracker-" + utc(ts).replace(/[-:]/g, "").replace("T", "-") + ".csv";

if (typeof module !== "undefined") {
  module.exports = { LIMIT, columns, strongest, cellText, arrange, toCsv, csvName };
}
