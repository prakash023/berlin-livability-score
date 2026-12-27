// Start-up: load the config and the exported data, then connect map, layer and controls.
import { createMap, addBasemap, addBoundary } from "./map.js";
import { createBuildingLayer, restyleBuildings, highlightBuilding } from "./layers.js";
import { buildSelector, renderLegend, renderInfo, renderProvenance } from "./controls.js";

// "no-cache": the browser may keep a copy, but must ask the server whether it is still current before using it.
async function loadJson(url) {
  const response = await fetch(url, { cache: "no-cache" });
  if (!response.ok) {
    throw new Error(`${url}: HTTP ${response.status}`);
  }
  return response.json();
}

// Address lookups are optional: if a file is missing or damaged, the map works without these addresses.
async function loadAddresses(url) {
  try {
    return (await loadJson(url)).addresses || {};
  } catch (err) {
    return {};
  }
}

async function start() {
  const { map, renderer } = createMap("map");   // basemap first, so it shows even if data fails to load
  const loading = document.getElementById("loading");

  // Basemap key from the local, Git-excluded file. A missing key must not stop the data from loading,
  // and the key value is never written to the page or the console.
  let basemapWarning = null;
  try {
    const local = await loadJson("config/basemap.local.json");
    if (!local.carto_key) throw new Error("no key");
    addBasemap(map, local.carto_key);
  } catch (err) {
    basemapWarning = "Basemap not shown: add your CARTO key to config/basemap.local.json";
  }

  const config = await loadJson("config/indicators.json");
  const info = await loadJson("data/data_info.json");

  // Two separate address sources for buildings without an address tag of their own.
  const [recovered, official] = await Promise.all([
    loadAddresses("data/recovered_addresses.json"),   // OSM address points
    loadAddresses("data/official_addresses.json"),    // official Berlin addresses, Quality A
  ]);

  document.getElementById("app-title").textContent = config.title;

  // An indicator is selectable only if the config marks it available AND the export contains it.
  const exported = new Set(info.indicators.map((i) => i.field));
  const isAvailable = (ind) => ind.status === "available" && exported.has(ind.field);
  const statsFor = (ind) => info.indicators.find((i) => i.field === ind.field);
  const indicators = config.indicators;
  let current = indicators.find(isAvailable);

  addBoundary(map, await loadJson("data/berlin_boundary.geojson"));

  loading.textContent = `Loading ${info.feature_count.toLocaleString("en-GB")} buildings...`;
  const apartments = await loadJson("data/apartments.geojson");

  const infoPanel = document.getElementById("info-panel");
  const legend = document.getElementById("legend");
  let selected = null;

  const showInfo = (feature) => {
    selected = feature;
    highlightBuilding(map, renderer, feature);
    renderInfo(infoPanel, feature, indicators, isAvailable, current, config, recovered, official);
  };

  const layer = createBuildingLayer(map, renderer, apartments, current, config, showInfo);

  const changeIndicator = (ind) => {
    current = ind;
    restyleBuildings(layer, current, config);
    renderLegend(legend, current, config, statsFor(current));
    if (selected) renderInfo(infoPanel, selected, indicators, isAvailable, current, config, recovered, official);
  };

  buildSelector(document.getElementById("indicator-selector"), indicators, isAvailable, current, changeIndicator);
  renderLegend(legend, current, config, statsFor(current));
  renderProvenance(document.getElementById("provenance"), info, Object.keys(official).length > 0);
  if (basemapWarning) {
    loading.textContent = basemapWarning;   // keep the message visible instead of hiding it
  } else {
    loading.classList.add("hidden");
  }
}

start().catch((err) => {
  const loading = document.getElementById("loading");
  loading.textContent = `Could not load the map data: ${err.message}`;
  loading.classList.add("error");
  console.error(err);
});
