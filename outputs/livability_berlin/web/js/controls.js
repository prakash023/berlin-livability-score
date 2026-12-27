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

// Address of a building: its own OSM tags first, then all addresses recovered from OSM address points
// (list of [street, house number, node ids], see recover_addresses.py), otherwise a short note.
function addressHtml(p, recovered) {
  const own = [p["addr:street"], p["addr:housenumber"]].filter(Boolean).join(" ");
  if (own) return escapeHtml(own);
  const found = recovered[`${p.osm_element}/${p.osm_id}`] || [];
  if (found.length === 0) return '<span class="hint">no address tag on the OSM building itself</span>';

  const numbersByStreet = new Map();
  found.forEach(([street, number]) => {
    numbersByStreet.set(street, [...(numbersByStreet.get(street) || []), number]);
  });
  const lines = [...numbersByStreet].map(([street, numbers]) => escapeHtml(`${street} ${numbers.join(", ")}`));
  const source = found.length === 1 ? "from an OSM address point" : `${found.length} addresses, from OSM address points`;
  return `${lines.join("<br>")}<br><span class="hint">(${source})</span>`;
}

export function renderInfo(container, feature, indicators, isAvailable, current, config, recovered) {
  const p = feature.properties;
  const osmUrl = `https://www.openstreetmap.org/${p.osm_element}/${p.osm_id}`;
  let html = `<p><a href="${osmUrl}" target="_blank" rel="noopener">${escapeHtml(p.osm_element)}/${escapeHtml(p.osm_id)}</a>`;
  if (p.name) html += `<br>${escapeHtml(p.name)}`;
  html += `<br>${addressHtml(p, recovered)}</p>`;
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

export function renderProvenance(container, info) {
  container.innerHTML =
    `Source: ${escapeHtml(info.source_gpkg)} (md5 ${escapeHtml(info.source_md5)})<br>` +
    `OSM buildings retrieved: ${escapeHtml(info.apartments_retrieved.join(", "))}<br>` +
    `Exported: ${escapeHtml(info.export_utc)} | ${info.feature_count.toLocaleString("en-GB")} buildings<br>` +
    "Distances are straight-line distances.";
}
