// Thematic layer: the apartment buildings are built once; switching indicator only changes their colours.
import { colorFor } from "./indicators.js";

function styleFor(feature, indicator, config) {
  const color = colorFor(feature.properties[indicator.field], indicator, config);
  return { color: color, weight: 0.5, fillColor: color, fillOpacity: 0.85 };
}

export function createBuildingLayer(map, renderer, geojson, indicator, config, onClick) {
  const layer = L.geoJSON(geojson, {
    renderer: renderer,
    style: (feature) => styleFor(feature, indicator, config),
    onEachFeature: (feature, featureLayer) => {
      featureLayer.on("click", () => onClick(feature));
    },
  });
  layer.addTo(map);
  return layer;
}

export function restyleBuildings(layer, indicator, config) {
  layer.setStyle((feature) => styleFor(feature, indicator, config));
}

// Outline of the selected building, drawn on top of the thematic layer.
let highlight = null;

export function highlightBuilding(map, renderer, feature) {
  if (highlight) {
    map.removeLayer(highlight);
  }
  highlight = L.geoJSON(feature, {
    renderer: renderer,
    style: { color: "#d62728", weight: 3, fill: false },
    interactive: false,
  }).addTo(map);
}
