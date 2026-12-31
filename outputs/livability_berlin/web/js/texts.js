// \u00a0 is a space without a line break, so that numbers and units stay together.
// German names, units and descriptions of the indicators. Class breaks, colours and directions stay in config/indicators.json.
export const TITLE = "Lebensqualität in Berlin: Erreichbarkeit im Vergleich";

const INDICATORS = {
  parks_800m: {
    label: "Parks",
    unit: "Parks",
    unitOne: "Park",
    description: "Anzahl der Parks im Umkreis von 800\u00a0m um jedes Mehrfamilienhaus.",
  },
  restaurants_cafes_800m: {
    label: "Restaurants und Cafés",
    unit: "Lokale",
    unitOne: "Lokal",
    description: "Anzahl der Restaurants und Cafés im Umkreis von 800\u00a0m um jedes Mehrfamilienhaus.",
  },
  public_transport_dist_m: {
    label: "Öffentlicher Verkehr",
    description: "Entfernung zur nächstgelegenen Haltestelle.",
  },
  school_dist_m: {
    label: "Schulen",
    description: "Entfernung zur nächstgelegenen Schule.",
  },
  supermarket_dist_m: {
    label: "Supermärkte",
    description: "Entfernung zum nächstgelegenen Supermarkt.",
  },
  livability_score: {
    label: "Gesamtbewertung",
    description: "Gesamtbewertung auf Basis von fünf gleich gewichteten Indikatoren. Sie vergleicht die Berliner Mehrfamilienhäuser " +
      "untereinander und ist kein absolutes Maß der Lebensqualität.",
  },
};

// What the coloured shapes on the map stand for: in the legend, and in short form above the map on phones.
export const MAP_NOTES = {
  buildings: {
    legend: "Die dargestellten Gebäude repräsentieren Mehrfamilienhäuser. Ihre Farben zeigen die jeweiligen Indikatorwerte, " +
      "nicht die Standorte der Einrichtungen.",
    short: "Gebäude = Mehrfamilienhäuser, nicht die Standorte der Einrichtungen.",
  },
  hexagons: {
    legend: "Jedes Hexagon fasst die Mehrfamilienhäuser in einer 1.000\u00a0m breiten Zelle zusammen. Die Farbe zeigt ihren Mittelwert, " +
      "nicht die Standorte der Einrichtungen.",
    short: "Hexagone = Mittelwerte der Mehrfamilienhäuser, nicht die Standorte der Einrichtungen.",
  },
};

export function withGermanTexts(config) {
  return { ...config, title: TITLE, indicators: config.indicators.map((ind) => ({ ...ind, ...INDICATORS[ind.field] })) };
}
