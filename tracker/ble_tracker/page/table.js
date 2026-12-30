// What the table holds: columns, sorting and filtering. No DOM here, so node can test it.
"use strict";

const LIMIT = 500;  // rows drawn: a busy place has more, and the filter finds them

const byName = (a, b) => a.localeCompare(b, "en", { numeric: true });
const sectorLabel = (key) => key.replace(/\/([0-2])$/, " S$1");

// The bits of a device's `flags`, in words
function flagText(flags) {
  const words = [[1, "cut short"], [2, "bad characters"], [4, "cleaned here"]]
    .filter(([bit]) => flags & bit).map(([, word]) => word);
  const unknown = flags & ~7;
  if (unknown) words.push("unknown 0x" + unknown.toString(16));
  return words.join(", ");
}

// What the app has rejected since it started: {radio: count} -> a sentence, or ""
function rejectedText(total, radios) {
  if (!total) return "";
  const worst = Object.entries(radios || {}).sort((a, b) => b[1] - a[1] || byName(a[0], b[0]));
  const listed = worst.slice(0, 5).map(([radio, n]) => radio + " " + n).join(", ");
  return `${total} ${total === 1 ? "message" : "messages"} rejected` + (listed ? ` (${listed}${worst.length > 5 ? ", \u2026" : ""})` : "") + ".";
}

// Radios whose messages were refused for their timestamps: {radio: [count, seconds off]} -> a sentence, or ""
function clockText(radios) {
  const worst = Object.entries(radios || {}).sort((a, b) => b[1][0] - a[1][0] || byName(a[0], b[0]));
  const listed = worst.slice(0, 5).map(([radio, [n, off]]) =>
    `${radio} ${n}, up to ${off > 0 ? "+" : ""}${Math.round(off)} s`).join("; ");
  return listed ? `Clock off: ${listed}${worst.length > 5 ? "; \u2026" : ""}.` : "";
}

// The Radios tab: a row for each radio heard from, and its columns
function radioRows(view) {
  const radios = view.radios || {}, accounts = view.accounts || {};
  const at = (object, key) => (Object.hasOwn(object, key) ? object[key] : null);
  const names = [...new Set([...Object.keys(radios), ...Object.keys(accounts)])].sort(byName);
  return names.map((name) => {
    const r = at(radios, name), a = at(accounts, name);
    const total = a ? a.accepted + a.refused : 0;
    return { ...a, offset: (a && a.offset) || {}, reasons: (a && a.reasons) || {}, name,
      type: r ? r.type : null, online: r ? r.online : null, rate: r ? r.rate : null,
      share: total ? Math.round(1000 * a.refused / total) / 10 : null };
  });
}

function radioColumns(view) {
  const ago = (t) => (t ? `${Math.max(0, Math.round(view.ts - t))} s ago` : "");
  const number = (id, label, value, title) => ({ id, label, title, numeric: true,
    value: (r) => { const v = value(r); return v === undefined ? null : v; } });
  const offset = (key, label, title) => number("offset:" + key, label, (r) => r.offset[key], title);
  const seconds = "The radio's timestamp less the app's clock, s; positive: the radio is ahead. Accepted or refused";
  return [
    { id: "radio", label: "Radio", value: (r) => r.name },
    offset("mean", "Clock avg s\n1 min", seconds),
    offset("last", "Clock\nlast s", seconds),
    { id: "type", label: "Type", value: (r) => r.type },
    { id: "state", label: "State", value: (r) => (r.online === null ? null : r.online ? "online" : "offline") },
    number("rate", "Messages/s", (r) => r.rate),
    number("accepted", "Accepted", (r) => r.accepted),
    number("refused", "Refused", (r) => r.refused),
    number("share", "Refused %", (r) => r.share),
    offset("min", "Clock min s\n1 min", seconds),
    offset("max", "Clock max s\n1 min", seconds),
    number("clock", "Refused\nfor clock", (r) => r.clock_refused,
      `More than ${view.max_clock_skew_s} s off`),
    number("untimed", "No\ntimestamp", (r) => r.untimed),
    number("flagged", "Flagged\nnames", (r) => r.flagged, "Messages with something wrong in the name"),
    { id: "reasons", label: "Refusals by reason",
      value: (r) => Object.entries(r.reasons).sort((a, b) => b[1] - a[1]).map(([why, n]) => `${why}: ${n}`)
        .join("; ") || null },
    { id: "last_refused", label: "Last refused", numeric: true,
      value: (r) => r.last_refused || null,
      text: (r) => (r.last_refused ? `${ago(r.last_refused)}, ${r.last_reason}` : "") },
  ];
}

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
  // only when advertisements from Home Assistant are in use
  if ((view.devices || []).some((d) => d.adv)) {
    out.push({ id: "maker", label: "Maker", title: "Home Assistant's device, else the advertisement",
      value: (d) => maker(d) });
    out.push({ id: "type", label: "Type", title: "Home Assistant's model, else the service it advertises",
      value: (d) => deviceType(d) });
  }
  // only when a device has had something wrong with its name
  if ((view.devices || []).some((d) => d.flags)) {
    out.push({ id: "flags", label: "Name flags", title: "What was wrong with the advertised name",
      value: (d) => (d.flags ? flagText(d.flags) : null) });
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

// Home Assistant's device knows best, else the advertisement
const maker = (d) => (d.ha_device && d.ha_device.manufacturer) || (d.adv && d.adv.maker) || null;
const deviceType = (d) => (d.ha_device && d.ha_device.model) || (d.adv && d.adv.type) || null;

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
    (d) => !q || [d.address, d.name, d.ha && d.ha.name, d.ha && d.ha.area, maker(d), deviceType(d)]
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
  module.exports = { LIMIT, flagText, rejectedText, clockText, radioRows, radioColumns, columns, strongest, cellText, arrange, toCsv, csvName };
}
