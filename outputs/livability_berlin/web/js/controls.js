// Indicator interactions: selector, legend, information panel and provenance footer.
import { colorFor, legendItems, directionText, formatValue } from "./indicators.js";
import { MAP_NOTES } from "./texts.js";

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
      note.textContent = " (noch nicht verfügbar)";
      label.appendChild(note);
    }
    form.appendChild(label);
  });
}

// view: "buildings" or "hexagons". The sentence on the direction of the values is only shown in the building view.
export function renderLegend(container, indicator, config, stats, view) {
  const rows = legendItems(indicator, config)
    .map((item) => `<div class="legend-row"><span class="swatch" style="background:${item.color}"></span>${escapeHtml(item.label)}</div>`)
    .join("");
  const range = stats
    ? `<p class="legend-text">Wertebereich: ${formatValue(stats.min, indicator)} bis ${formatValue(stats.max, indicator)}</p>`
    : "";
  const direction = view === "buildings" ? `<p class="legend-text">${directionText(indicator)}</p>` : "";
  container.innerHTML =
    `<p class="legend-text"><strong>${escapeHtml(indicator.label)}</strong><br>${escapeHtml(indicator.description)}</p>` +
    `<p class="legend-text map-meaning">${MAP_NOTES[view].legend}</p>` + direction + rows + range;
}

// Short explanation above the map. It is only visible on narrow screens, where the legend must be scrolled to.
export function renderMapNote(container, indicator, view) {
  container.innerHTML = `<strong>${escapeHtml(indicator.label)}:</strong> ${escapeHtml(indicator.description.split(". ")[0].replace(/\.$/, ""))}.` +
    `<br>${MAP_NOTES[view].short}`;
}

// From this number of addresses on, the list is folded so that the indicator table stays in view.
const FOLD_FROM = 10;

// Address lines with their source label; long lists are folded under the street names.
function addressListHtml(streets, lines, count, source) {
  const list = lines.map(escapeHtml).join("<br>");
  const hint = `<span class="hint">(${source})</span>`;
  if (count < FOLD_FROM) return `${list}<br>${hint}`;
  const names = [...new Set(streets)].join(", ");
  return `<details class="address-list"><summary>${escapeHtml(names)}: alle ${count} anzeigen</summary>${list}</details>${hint}`;
}

// Official Berlin addresses: list of [street, postcode, [[house number, adressid, hko_id], ...]].
// One line per street and postcode; a building can have addresses in several streets and postcodes.
function officialHtml(groups) {
  const count = groups.reduce((sum, [, , numbers]) => sum + numbers.length, 0);
  const lines = groups
    .map(([street, postcode, numbers]) => `${street} ${numbers.map(([number]) => number).join(", ")} (${postcode})`);
  const source = count === 1 ? "amtliche Berliner Adresse, Qualität A" : `${count} amtliche Berliner Adressen, Qualität A`;
  return addressListHtml(groups.map(([street]) => street), lines, count, source);
}

// Address of a building. The three sources are never mixed: its own OSM tags first, then all addresses recovered
// from OSM address points (list of [street, house number, node ids], see recover_addresses.py), then the official
// Berlin addresses, otherwise a short note.
function addressHtml(p, recovered, official) {
  const own = [p["addr:street"], p["addr:housenumber"]].filter(Boolean).join(" ");
  if (own) return `${escapeHtml(own)}<br><span class="hint">(direkt am OSM-Gebäude eingetragen)</span>`;
  const id = `${p.osm_element}/${p.osm_id}`;
  const found = recovered[id] || [];
  if (found.length === 0 && official[id]) return officialHtml(official[id]);
  if (found.length === 0) return '<span class="hint">Keine Adresse am OSM-Gebäude eingetragen</span>';

  const numbersByStreet = new Map();
  found.forEach(([street, number]) => {
    numbersByStreet.set(street, [...(numbersByStreet.get(street) || []), number]);
  });
  const lines = [...numbersByStreet].map(([street, numbers]) => `${street} ${numbers.join(", ")}`);
  const source = found.length === 1 ? "aus einem OSM-Adresspunkt" : `${found.length} Adressen aus OSM-Adresspunkten`;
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

// "2026-12-24" becomes "24.12.2026".
const germanDate = (isoDate) => isoDate.slice(0, 10).split("-").reverse().join(".");

export function renderProvenance(container, info, hasOfficial) {
  container.innerHTML =
    `Quelle: ${escapeHtml(info.source_gpkg)} (MD5 ${escapeHtml(info.source_md5)})<br>` +
    `OSM-Gebäude abgerufen am: ${escapeHtml(info.apartments_retrieved.map(germanDate).join(", "))}<br>` +
    `Exportiert am: ${escapeHtml(germanDate(info.export_utc))}, ${escapeHtml(info.export_utc.slice(11, 16))} Uhr (UTC) | ` +
    `${info.feature_count.toLocaleString("de-DE")} Mehrfamilienhäuser<br>` +
    "Alle Entfernungen sind Luftlinien." +
    (hasOfficial ? "<br>Amtliche Adressen: Adressen Berlin, Amt für Statistik Berlin-Brandenburg / Geoportal Berlin (30.06.2026)" : "");
}
