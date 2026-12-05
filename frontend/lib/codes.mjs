/** Collapse whitespace in a short code. Keep typed order and case. */
export function formatShortCode(value) {
  if (value == null) return "";
  return String(value).replace(/\s+/g, "");
}

/** Code first, then the name. Internal spaces stay in the name. */
export function codeNameLabel(code, name) {
  const short = formatShortCode(code);
  const title = name == null ? "" : String(name);
  if (short && title) return `${short} · ${title}`;
  return short || title;
}
