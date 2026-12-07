// Client-side paging for lists the API returns whole (history, recent events).
export function pageCount(total, size) {
  return Math.max(1, Math.ceil(total / size));
}

export function pageSlice(items, page, size) {
  const safe = Math.min(Math.max(1, page), pageCount(items.length, size));
  return { items: items.slice((safe - 1) * size, safe * size), page: safe, pages: pageCount(items.length, size), total: items.length };
}

export function initials(name) {
  const parts = String(name || "").trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return "?";
  return (parts[0][0] + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}
