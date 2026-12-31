// 3D hexagon map: colour = mean indicator value (existing classes), height = mean normalised score (taller = better).
// MapLibre is loaded only when createHexagonMap() is called for the first time.
import { classColor, formatValue } from "./indicators.js";
import { userError } from "./errors.js";

const LIBRARY = "https://unpkg.com/maplibre-gl@5.24.2/dist/maplibre-gl";
const INTEGRITY = {
  js: "sha256-6ZgdNFWrBbxJPxG37BYUjURFM1ci3B9I7/uKvM+Jbbk=",
  css: "sha256-qx5w1Z7EBGW65+cDDaLzzPKBM/1QLmK9WY7vut/XpzI=",
};

// Drawing only: none of these values is stored in the data.
const HEIGHT_M = 5000;          // drawn height of a normalised score of 1
const BASE_M = 350;             // same thin base under every hexagon, so that a score of 0 stays visible
const EDGE_M = 60;              // thickness of the coloured top; the outline starts at the same distance below it
const VIEW = { pitch: 34, bearing: 0 };       // north is up, as in the 2D maps
const SPACE_ABOVE = 0.06;       // free space for tall hexagons, as a share of the map height
const DARK = { outside: "#161b22", berlin: "#3d4652", boundary: "#c3cad4", selected: "#ff4d4f" };
const CONTRAST = 2.4;           // outline of a hexagon to its own colour, 1 = invisible
const BELOW_TOP_M = 8;          // the outline ends this far below the coloured top, so that it is visible all the way round
const SUN = 250;                // walls facing this compass direction are the brightest

function addTag(name, attributes) {
  return new Promise((resolve, reject) => {
    const tag = Object.assign(document.createElement(name), attributes, { crossOrigin: "" });
    tag.onload = resolve;
    tag.onerror = () => reject(userError("Die 3D-Bibliothek ist nicht erreichbar."));
    document.head.appendChild(tag);
  });
}

let library = null;
function loadLibrary() {
  library = library || Promise.all([
    addTag("script", { src: `${LIBRARY}.js`, integrity: INTEGRITY.js }),
    addTag("link", { rel: "stylesheet", href: `${LIBRARY}.css`, integrity: INTEGRITY.css }),
  ]).catch((err) => {
    library = null;              // the next attempt loads it again
    throw err;
  });
  return library;
}

// ---------------- geometry: every hexagon becomes six walls, an edge and a top ----------------
function scaled(ring, centre, factor) {
  return ring.map(([x, y]) => [centre[0] + (x - centre[0]) * factor, centre[1] + (y - centre[1]) * factor]);
}

function polygon(ring, properties) {
  return { type: "Feature", properties, geometry: { type: "Polygon", coordinates: [ring] } };
}

function splitHexagon(feature) {
  const outer = feature.geometry.coordinates[0];
  const corners = outer.slice(0, 6);
  const centre = [0, 1].map((k) => corners.reduce((sum, c) => sum + c[k], 0) / 6);
  const body = scaled(outer, centre, 0.95);          // thin gap between neighbours
  const inner = scaled(outer, centre, 0.80);
  const parts = [];
  for (let i = 0; i < 6; i += 1) {
    const east = ((body[i][0] + body[i + 1][0]) / 2 - centre[0]) * Math.cos((centre[1] * Math.PI) / 180);
    const north = (body[i][1] + body[i + 1][1]) / 2 - centre[1];
    const direction = (Math.atan2(east, north) * 180) / Math.PI;
    const light = 0.62 + 0.2 * Math.cos(((direction - SUN) * Math.PI) / 180);
    parts.push(polygon([body[i], body[i + 1], inner[i + 1], inner[i], body[i]],
      { ...feature.properties, part: "wall", light: Math.round(light * 100) / 100 }));
  }
  parts.push(polygon(body, { ...feature.properties, part: "edge" }));
  parts.push(polygon(scaled(outer, centre, 0.88), { ...feature.properties, part: "top" }));
  return parts;
}

// ---------------- colours ----------------
const channels = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));

// MapLibre adds 3 % brightness to every surface; it is taken off here so that tops have the legend colour.
const paint = (rgb) => `rgb(${rgb.map((v) => Math.min(255, Math.max(0, v - 0.03 * 255)).toFixed(2)).join(",")})`;

// Adaptive outline: dark around light hexagons, light around dark hexagons, so that equal neighbours stay separate.
const brightness = (rgb) => rgb.map((v) => v / 255).map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
  .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
const contrast = (a, b) => (Math.max(brightness(a), brightness(b)) + 0.05) / (Math.min(brightness(a), brightness(b)) + 0.05);

function outline(fill) {
  const target = brightness(fill) > 0.179 ? 0 : 255;             // 0.179: black and white are equally far away
  let line = fill;
  for (let share = 0; share <= 1 && contrast(line, fill) < CONTRAST; share += 0.01) line = fill.map((v) => v + (target - v) * share);
  return line;
}

// Expression "colour of the class of the mean value", with a function that changes the colour (outline, darker wall).
function classExpression(indicator, config, change) {
  const color = (i) => paint(change(channels(classColor(i, indicator, config))));
  return ["step", ["get", indicator.field], color(0), ...indicator.breaks.flatMap((b, i) => [b, color(i + 1)])];
}

function wallExpression(indicator, config, lights) {
  const byLight = lights.flatMap((l) => [l, classExpression(indicator, config, (rgb) => rgb.map((v) => v * l))]);
  return ["case", ...byLight.reduce((list, item, i) => {
    if (i % 2 === 0) list.push(["==", ["get", "light"], item]);
    else list.push(item);
    return list;
  }, []), "#000000"];
}

// ---------------- map ----------------
const LOCALE = {                 // built-in texts of MapLibre that can appear here
  "Map.Title": "3D-Hexagons",
  "NavigationControl.ZoomIn": "Vergrößern",
  "NavigationControl.ZoomOut": "Verkleinern",
  "NavigationControl.ResetBearing": "Ziehen, um die Karte zu drehen; klicken, um nach Norden auszurichten",
  "AttributionControl.ToggleAttribution": "Quellenangabe ein- oder ausblenden",
};

export async function createHexagonMap(container, hexagons, boundary, indicator, config, onSelect) {
  await loadLibrary();
  const parts = hexagons.features.flatMap(splitHexagon);
  const lights = [...new Set(parts.filter((p) => p.properties.part === "wall").map((p) => p.properties.light))];
  const map = new maplibregl.Map({
    container,
    ...VIEW,
    center: [13.4, 52.52],
    zoom: 9,
    maxPitch: 70,
    minZoom: 8,
    maxZoom: 14,
    attributionControl: { compact: false, customAttribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap-Mitwirkende</a>, ODbL' },
    locale: LOCALE,
    style: {
      version: 8,
      light: { intensity: 0 },                       // no extra lighting: the wall colours are set above
      sources: {
        berlin: { type: "geojson", data: boundary },
        hexagons: { type: "geojson", data: { type: "FeatureCollection", features: parts }, tolerance: 0 },
      },
      layers: [
        { id: "outside", type: "background", paint: { "background-color": DARK.outside } },
        { id: "berlin", type: "fill", source: "berlin", paint: { "fill-color": DARK.berlin } },
        { id: "boundary", type: "line", source: "berlin", paint: { "line-color": DARK.boundary, "line-width": 1.6 } },
      ],
    },
  });
  map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "top-right");
  await new Promise((resolve) => map.once("load", resolve));

  // The whole city fills the map, on every screen size.
  function showBerlin() {
    const points = boundary.features.flatMap((f) => f.geometry.coordinates.flat(2));
    const place = () => points.map((p) => map.project(p));
    const { clientWidth: width, clientHeight: height } = map.getContainer();
    for (let i = 0; i < 4; i += 1) {                 // repeated, because the perspective changes with the zoom
      const spots = place();
      const xs = spots.map((p) => p.x);
      const ys = spots.map((p) => p.y);
      const [left, right, top, bottom] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
      const factor = Math.min((width * 0.92) / (right - left), (height * (0.92 - SPACE_ABOVE)) / (bottom - top));
      map.jumpTo({ center: map.unproject([(left + right) / 2, (top + bottom) / 2 - (height * SPACE_ABOVE) / 2 / factor]), zoom: map.getZoom() + Math.log2(factor) });
    }
  }
  showBerlin();

  const roof = (ind) => ["+", BASE_M, ["*", HEIGHT_M, ["get", `height_${ind.field}`]]];
  for (const part of ["wall", "edge", "top"]) {
    map.addLayer({ id: part, type: "fill-extrusion", source: "hexagons", filter: ["==", ["get", "part"], part],
      paint: { "fill-extrusion-vertical-gradient": false } });
  }
  let selected = "";
  let current = indicator;
  const paintEdge = () => map.setPaintProperty("edge", "fill-extrusion-color",
    ["case", ["==", ["get", "hex_id"], selected], DARK.selected, classExpression(current, config, outline)]);

  function setIndicator(ind) {
    current = ind;
    const top = roof(ind);
    map.setPaintProperty("wall", "fill-extrusion-height", top);
    map.setPaintProperty("edge", "fill-extrusion-base", top);
    map.setPaintProperty("edge", "fill-extrusion-height", ["+", top, 2 * EDGE_M - BELOW_TOP_M]);
    map.setPaintProperty("top", "fill-extrusion-base", ["+", top, EDGE_M]);
    map.setPaintProperty("top", "fill-extrusion-height", ["+", top, 2 * EDGE_M]);
    map.setPaintProperty("wall", "fill-extrusion-color", wallExpression(ind, config, lights));
    map.setPaintProperty("top", "fill-extrusion-color", classExpression(ind, config, (rgb) => rgb));
    paintEdge();
  }
  setIndicator(indicator);

  for (const part of ["wall", "edge", "top"]) {
    map.on("mouseenter", part, () => { map.getCanvas().style.cursor = "pointer"; });
    map.on("mouseleave", part, () => { map.getCanvas().style.cursor = ""; });
  }
  map.on("click", (event) => {
    const hit = map.queryRenderedFeatures(event.point, { layers: ["wall", "edge", "top"] })[0];
    if (!hit) return;
    selected = hit.properties.hex_id;
    paintEdge();
    onSelect(hit.properties);
  });
  return { map, setIndicator, showBerlin };
}

// ---------------- texts ----------------
// Means are decimal numbers, also for counts: "4,7 Parks" belongs to "< 5 Parks".
export const forMeans = (indicator) => ({ ...indicator, type: "float" });

export const HEIGHT_NOTE = "Höhe: Mittelwert der normalisierten Bewertung. " +
  "Alle Hexagone stehen auf dem gleichen dünnen Sockel. Gebiete ohne Mehrfamilienhäuser bleiben leer.";

export function hexagonInfoHtml(properties, indicators, current) {
  const count = properties.buildings;
  const rows = indicators.map((ind) => `<tr class="${ind.field === current.field ? "current" : ""} ${ind.group || ""}"><th>${ind.label}</th>` +
    `<td class="value">${formatValue(properties[ind.field], forMeans(ind))}</td></tr>`).join("");
  return `<div class="building">${count.toLocaleString("de-DE")} ${count === 1 ? "Mehrfamilienhaus" : "Mehrfamilienhäuser"}` +
    `<br><span class="hint">${count < 5 ? "Mittelwerte aus sehr wenigen Gebäuden" : "Mittelwerte"}</span></div><table>${rows}</table>`;
}
