// Start-up: load the config and the exported data, then connect map, layer and controls.
// The 3D hexagon map is a second view with the same indicator selection; it is loaded when it is opened for the first time.
import { createMap, addBasemap, addBoundary } from "./map.js";
import { createBuildingLayer, restyleBuildings, highlightBuilding } from "./layers.js";
import { buildSelector, renderLegend, renderMapNote, renderInfo, renderProvenance } from "./controls.js";
import { createHexagonMap, forMeans, hexagonInfoHtml, HEIGHT_NOTE } from "./hexagons.js";
import { withGermanTexts } from "./texts.js";
import { userError, userText } from "./errors.js";

// "no-cache": the browser may keep a copy, but must ask the server whether it is still current before using it.
async function loadJson(url) {
  let response;
  try {
    response = await fetch(url, { cache: "no-cache" });
  } catch (err) {
    throw userError(`${url} ist nicht erreichbar.`, err);
  }
  if (!response.ok) throw userError(`${url} wurde nicht geladen (HTTP ${response.status}).`);
  try {
    return await response.json();
  } catch (err) {
    throw userError(`${url} ist beschädigt oder unvollständig.`, err);
  }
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
    basemapWarning = "Hintergrundkarte nicht verfügbar: Bitte CARTO-Schlüssel in config/basemap.local.json eintragen.";
  }

  const config = withGermanTexts(await loadJson("config/indicators.json"));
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

  const boundary = await loadJson("data/berlin_boundary.geojson");
  addBoundary(map, boundary);

  loading.textContent = `${info.feature_count.toLocaleString("de-DE")} Mehrfamilienhäuser werden geladen ...`;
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

  const hexagonView = createHexagonView(config, indicators.filter(isAvailable), boundary, () => current);
  const showLegend = () => {
    if (hexagonView.isOpen()) hexagonView.showTexts(legend);
    else renderLegend(legend, current, config, statsFor(current), "buildings");
    renderMapNote(document.getElementById("map-note"), current, hexagonView.isOpen() ? "hexagons" : "buildings");
  };

  const changeIndicator = (ind) => {
    current = ind;
    restyleBuildings(layer, current, config);
    showLegend();
    hexagonView.update();
    if (selected) renderInfo(infoPanel, selected, indicators, isAvailable, current, config, recovered, official);
  };

  buildSelector(document.getElementById("indicator-selector"), indicators, isAvailable, current, changeIndicator);
  showLegend();
  buildViewSwitch(hexagonView, showLegend);
  renderProvenance(document.getElementById("provenance"), info, Object.keys(official).length > 0);
  if (basemapWarning) {
    loading.textContent = basemapWarning;   // keep the message visible instead of hiding it
  } else {
    loading.classList.add("hidden");
  }
}

// The 3D view lies on top of the building map, which keeps its position, zoom and selected building.
function createHexagonView(config, indicators, boundary, getCurrent) {
  const byId = (id) => document.getElementById(id);
  const message = byId("hexagon-loading");
  let open = false;
  let info = null;            // value ranges of the hexagons
  let view = null;            // the 3D map, once it is ready
  let loading = false;
  let selected = null;
  byId("height-note").textContent = HEIGHT_NOTE;

  const showTexts = (legend) => {
    renderLegend(legend, forMeans(getCurrent()), config, info && info.ranges[getCurrent().field], "hexagons");
    if (selected) byId("hexagon-info").innerHTML = hexagonInfoHtml(selected, indicators, getCurrent());
  };
  // The hidden 3D map is not redrawn; it takes over the current indicator when it is opened again.
  const update = () => {
    if (open && view) view.setIndicator(getCurrent());
  };

  async function load() {
    loading = true;
    message.textContent = "3D-Hexagons werden geladen ...";
    message.classList.remove("hidden", "error");
    try {
      const [hexagons, hexagonInfo] = await Promise.all(["data/hexagons.geojson", "data/hexagons_info.json"].map(loadJson));
      info = hexagonInfo;
      view = await createHexagonMap("hexagon-map", hexagons, boundary, getCurrent(), config, (properties) => {
        selected = properties;
        showTexts(byId("legend"));
      });
      message.classList.add("hidden");
    } catch (err) {
      byId("hexagon-map").replaceChildren();
      message.textContent = `Die 3D-Hexagons konnten nicht geladen werden. ${userText(err, "Möglicherweise unterstützt der Browser kein WebGL.")} ` +
        "Die Gebäudeansicht funktioniert weiterhin.";
      message.classList.add("error");
      console.error(err);
    }
    loading = false;
  }

  async function setOpen(value) {
    open = value;
    byId("hexagon-view").classList.toggle("hidden", !open);
    byId("hexagon-panel").hidden = !open;
    byId("height-note").hidden = !open;
    byId("building-panel").hidden = open;
    if (open && !view && !loading) {
      await load();
      if (open) showTexts(byId("legend"));       // now with the value range
    }
    update();
  }
  return { isOpen: () => open, setOpen, update, showTexts };
}

function buildViewSwitch(hexagonView, showLegend) {
  const buttons = [...document.querySelectorAll("#view-switch button")];
  buttons.forEach((button) => {
    button.disabled = false;
    button.addEventListener("click", () => {
      buttons.forEach((b) => b.setAttribute("aria-pressed", String(b === button)));
      hexagonView.setOpen(button.dataset.view === "hexagons");
      showLegend();
    });
  });
}

start().catch((err) => {
  const loading = document.getElementById("loading");
  loading.textContent = `Die Kartendaten konnten nicht geladen werden. ${userText(err, "Bitte laden Sie die Seite neu.")}`;
  loading.classList.add("error");
  console.error(err);
});
