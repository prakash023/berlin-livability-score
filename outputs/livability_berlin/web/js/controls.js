// Indicator interactions: selector, legend, information panel and provenance footer.
import { colorFor, legendItems, directionText, formatValue } from "./indicators.js";

function escapeHtml(text) {
  return String(text).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

// One radio button per indicator in the config; pending or not-exported indicators are disabled.
export function buildSelector(form, indicators, isAvailable, current, onChange) {
  form.innerHTML = "";
  indicators.forEach((ind) => {
    const available = isAvailable(ind);
    const label = document.createElement("label");
    if (!available) label.className = "disabled";
    if (ind.group === "composite") label.classList.add("composite");   // set apart from the raw indicators
    const input = document.createElement("input");
    input.type = "radio";
    input.name = "indicator";
    input.value = ind.field;
    input.disabled = !available;
    input.checked = current && ind.field === current.field;
    input.addEventListener("change", () => onChange(ind));
    label.appendChild(input);
    label.appendChild(document.createTextNode(" " + ind.label));
    if (!available) {
      const note = document.createElement("span");
      note.className = "pending-note";
      note.textContent = " (not yet available)";
      label.appendChild(note);
    }
    form.appendChild(label);
  });
}

export function renderLegend(container, indicator, config, stats) {
  const rows = legendItems(indicator, config)
    .map((item) => `<div class="legend-row"><span class="swatch" style="background:${item.color}"></span>${escapeHtml(item.label)}</div>`)
    .join("");
  const range = stats
    ? `<p class="legend-text">Data range: ${formatValue(stats.min, indicator)} to ${formatValue(stats.max, indicator)}</p>`
    : "";
  container.innerHTML =
    `<p class="legend-text"><strong>${escapeHtml(indicator.label)}</strong><br>${escapeHtml(indicator.description)}</p>` +
    `<p class="legend-text">${directionText(indicator)}</p>` + rows + range;
}

// From this number of addresses on, the list is folded so that the indicator table stays in view.
const FOLD_FROM = 10;

// Address lines with their source label; long lists are folded under the street names.
function addressListHtml(streets, lines, count, source) {
  const list = lines.map(escapeHtml).join("<br>");
  const hint = `<span class="hint">(${source})</span>`;
  if (count < FOLD_FROM) return `${list}<br>${hint}`;
  const names = [...new Set(streets)].join(", ");
  return `<details class="address-list"><summary>${escapeHtml(names)}: show all ${count}</summary>${list}</details>${hint}`;
}

// Official Berlin addresses: list of [street, postcode, [[house number, adressid, hko_id], ...]].
// One line per street and postcode; a building can have addresses in several streets and postcodes.
function officialHtml(groups) {
  const count = groups.reduce((sum, [, , numbers]) => sum + numbers.length, 0);
  const lines = groups
    .map(([street, postcode, numbers]) => `${street} ${numbers.map(([number]) => number).join(", ")} (${postcode})`);
  const source = count === 1 ? "official Berlin address, Quality A" : `${count} official Berlin addresses, Quality A`;
  return addressListHtml(groups.map(([street]) => street), lines, count, source);
}

// Address of a building. The three sources are never mixed: its own OSM tags first, then all addresses recovered
// from OSM address points (list of [street, house number, node ids], see recover_addresses.py), then the official
// Berlin addresses, otherwise a short note.
function addressHtml(p, recovered, official) {
  const own = [p["addr:street"], p["addr:housenumber"]].filter(Boolean).join(" ");
  if (own) return `${escapeHtml(own)}<br><span class="hint">(from the OSM building itself)</span>`;
  const id = `${p.osm_element}/${p.osm_id}`;
  const found = recovered[id] || [];
  if (found.length === 0 && official[id]) return officialHtml(official[id]);
  if (found.length === 0) return '<span class="hint">no address tag on the OSM building itself</span>';

  const numbersByStreet = new Map();
  found.forEach(([street, number]) => {
    numbersByStreet.set(street, [...(numbersByStreet.get(street) || []), number]);
  });
  const lines = [...numbersByStreet].map(([street, numbers]) => `${street} ${numbers.join(", ")}`);
  const source = found.length === 1 ? "from an OSM address point" : `${found.length} addresses, from OSM address points`;
  return addressListHtml([...numbersByStreet.keys()], lines, found.length, source);
}

export function renderInfo(container, feature, indicators, isAvailable, current, config, recovered, official) {
  const p = feature.properties;
  const osmUrl = `https://www.openstreetmap.org/${p.osm_element}/${p.osm_id}`;
  let html = `<div class="building"><a href="${osmUrl}" target="_blank" rel="noopener">${escapeHtml(p.osm_element)}/${escapeHtml(p.osm_id)}</a>`;
  if (p.name) html += `<br>${escapeHtml(p.name)}`;
  html += `<br>${addressHtml(p, recovered, official)}</div>`;
  html += "<table>";
  indicators.filter(isAvailable).forEach((ind) => {
    const value = p[ind.field];
    const cls = [current && ind.field === current.field ? "current" : "", ind.group === "composite" ? "composite" : ""].join(" ").trim();
    html += `<tr${cls ? ` class="${cls}"` : ""}><th>${escapeHtml(ind.label)}</th><td class="value">${formatValue(value, ind)}` +
      `<span class="swatch-inline" style="background:${colorFor(value, ind, config)}"></span></td></tr>`;
  });
  html += "</table>";
  container.innerHTML = html;
}

export function renderProvenance(container, info, hasOfficial) {
  container.innerHTML =
    `Source: ${escapeHtml(info.source_gpkg)} (md5 ${escapeHtml(info.source_md5)})<br>` +
    `OSM buildings retrieved: ${escapeHtml(info.apartments_retrieved.join(", "))}<br>` +
    `Exported: ${escapeHtml(info.export_utc)} | ${info.feature_count.toLocaleString("en-GB")} buildings<br>` +
    "Distances are straight-line distances." +
    (hasOfficial ? "<br>Official addresses: Adressen Berlin, Amt für Statistik Berlin-Brandenburg / Geoportal Berlin (30 Jun 2026)" : "");
}
