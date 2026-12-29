// Splits the "resolution" text stored with an indexed failure into a category, a source link and a note.
export function parseResolution(text) {
  const result = { category: null, source: null, note: "" };
  if (!text) return result;
  const rest = [];
  text
    .split(";")
    .map((part) => part.trim())
    .filter(Boolean)
    .forEach((part) => {
      const category = part.match(/^hand-labeled category:\s*(.+)$/i);
      const source = part.match(/^source:\s*(https?:\/\/\S+)$/i);
      if (category) result.category = category[1];
      else if (source) result.source = source[1];
      else rest.push(part);
    });
  result.note = rest.join("; ");
  return result;
}

export function prettyCategory(category) {
  const text = String(category).replace(/_/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function sourceLabel(url) {
  const match = String(url).match(/github\.com\/([^/]+\/[^/]+)\/actions\/runs\/(\d+)/);
  return match ? `${match[1]} · run ${match[2]}` : url;
}