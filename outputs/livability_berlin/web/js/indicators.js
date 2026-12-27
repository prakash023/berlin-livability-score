// Classification shared by the map and the legend, so both always use the same classes and colours.
// breaks are the lower bounds of classes 2..n: class 0 is value < breaks[0], the last class is value >= the last break.

export function classIndex(value, indicator) {
  let i = 0;
  while (i < indicator.breaks.length && value >= indicator.breaks[i]) {
    i += 1;
  }
  return i;
}

// Darker always means better: for "lower is better" indicators the palette is used in reverse.
// Each indicator has its own palette (light to dark); config.palette is the fallback.
export function classColor(index, indicator, config) {
  const palette = indicator.palette || config.palette;
  return indicator.better === "lower" ? palette[palette.length - 1 - index] : palette[index];
}

export function colorFor(value, indicator, config) {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return config.no_data_color;
  }
  return classColor(classIndex(value, indicator), indicator, config);
}

function formatNumber(value, indicator) {
  if (indicator.type === "int") {
    return value.toLocaleString("en-GB");
  }
  return value.toLocaleString("en-GB", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
}

// Value as shown in the information panel, e.g. "153.7 m" or "13 parks".
export function formatValue(value, indicator) {
  if (value === null || value === undefined) {
    return "no data";
  }
  const unit = indicator.unit ? ` ${indicator.unit}` : "";
  return formatNumber(value, indicator) + unit;
}

// Text for one class, e.g. "0-4" (integers) or "100-<200 m" (decimals).
function classLabel(index, indicator) {
  const b = indicator.breaks;
  const unit = indicator.unit ? ` ${indicator.unit}` : "";
  if (indicator.type === "int") {
    if (index === 0) return `0-${b[0] - 1}${unit}`;
    if (index === b.length) return `>= ${b[b.length - 1]}${unit}`;
    return `${b[index - 1]}-${b[index] - 1}${unit}`;
  }
  if (index === 0) return `< ${b[0]}${unit}`;
  if (index === b.length) return `>= ${b[b.length - 1]}${unit}`;
  return `${b[index - 1]}-<${b[index]}${unit}`;
}

// Legend rows in value order (low to high), each with the colour used on the map.
export function legendItems(indicator, config) {
  const items = [];
  for (let i = 0; i <= indicator.breaks.length; i += 1) {
    items.push({ label: classLabel(i, indicator), color: classColor(i, indicator, config) });
  }
  return items;
}

export function directionText(indicator) {
  if (indicator.group === "composite") return "Higher is better (darker colours).";
  return indicator.better === "lower" ? "Shorter is better (darker colours)." : "More is better (darker colours).";
}
