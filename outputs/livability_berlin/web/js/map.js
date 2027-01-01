// Map initialisation: Leaflet map, CartoDB Positron basemap, one canvas renderer, Berlin outline.
// Leaflet is loaded as a classic script in index.html and is available as the global L.
// The CARTO key is not stored here: main.js reads it from config/basemap.local.json (excluded from Git)
// and Leaflet inserts it into the {key} placeholder at run time.

const POSITRON_URL = "https://basemaps.cartocdn.com/rastertiles/light_all/{z}/{x}/{y}{r}.png?key={key}";
const POSITRON_ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap-Mitwirkende</a>, ' +
  '&copy; <a href="https://carto.com/attribution/">CARTO</a>';

export function createMap(elementId) {
  const map = L.map(elementId, { preferCanvas: true, zoomControl: false });
  // the usual Leaflet controls, with German tooltips
  L.control.zoom({ zoomInTitle: "Vergrößern", zoomOutTitle: "Verkleinern" }).addTo(map);
  const credit = map.attributionControl;
  credit.setPrefix(credit.options.prefix.replace("A JavaScript library for interactive maps", "JavaScript-Bibliothek für interaktive Karten"));
  map.setView([52.52, 13.405], 10);   // Berlin, until the boundary is loaded
  const renderer = L.canvas({ padding: 0.5 });
  return { map, renderer };
}

export function addBasemap(map, key) {
  L.tileLayer(POSITRON_URL, {
    key: key,
    attribution: POSITRON_ATTRIBUTION,
    maxNativeZoom: 18,   // CARTO has no tiles above zoom 18: Leaflet enlarges them for zoom 19 and 20
    maxZoom: 20,
  }).addTo(map);
}

export function addBoundary(map, boundaryGeojson) {
  const outline = L.geoJSON(boundaryGeojson, {
    style: { color: "#525252", weight: 2, fill: false, dashArray: "4 4" },
    interactive: false,
  }).addTo(map);
  map.fitBounds(outline.getBounds());
  return outline;
}
