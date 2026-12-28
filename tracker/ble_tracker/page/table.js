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

if (typeof module !== "undefined") module.exports = { LIMIT, columns, strongest, cellText, arrange };
