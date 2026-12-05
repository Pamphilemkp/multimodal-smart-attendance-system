import { describeRequestError } from "./clientErrors.mjs";

export class ApiError extends Error {
  constructor(status, detail, errors) {
    super(typeof detail === "string" ? detail : "Request failed");
    this.name = "ApiError";
    this.status = status;
    this.errors = errors || [];
  }
}

export function readCookie(name) {
  if (typeof document === "undefined") return "";
  const parts = document.cookie.split(";").map((item) => item.trim());
  const found = parts.find((item) => item.startsWith(`${name}=`));
  return found ? decodeURIComponent(found.slice(name.length + 1)) : "";
}

async function csrfToken() {
  const existing = readCookie("csrf_token");
  if (existing) return existing;
  try {
    const response = await fetch("/api/v1/auth/csrf", { credentials: "include" });
    if (!response.ok) return "";
    const payload = await response.json();
    return payload.csrf_token || readCookie("csrf_token");
  } catch (error) {
    throw new ApiError(0, describeRequestError(error));
  }
}

export async function api(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = { ...(options.headers || {}) };
  let body = options.body;
  if (body && !(body instanceof FormData) && typeof body !== "string") {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }
  if (method !== "GET" && method !== "HEAD") {
    const token = await csrfToken();
    if (token) headers["X-CSRF-Token"] = token;
  }
  let response;
  try {
    response = await fetch(path, {
      method,
      headers,
      body,
      credentials: "include",
    });
  } catch (error) {
    throw new ApiError(0, describeRequestError(error));
  }
  if (
    response.status === 401 &&
    options.retry !== false &&
    !path.includes("/auth/login") &&
    !path.includes("/auth/refresh")
  ) {
    const token = readCookie("csrf_token");
    const refreshed = await fetch("/api/v1/auth/refresh", {
      method: "POST",
      credentials: "include",
      headers: token ? { "X-CSRF-Token": token } : {},
    });
    if (refreshed.ok) return api(path, { ...options, retry: false });
  }
  const text = await response.text();
  let payload = null;
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = { detail: text };
    }
  }
  if (!response.ok) {
    throw new ApiError(response.status, payload?.detail || response.statusText, payload?.errors);
  }
  return payload;
}

export async function downloadCsv(path, filename) {
  const response = await fetch(path, { credentials: "include" });
  if (!response.ok) {
    const text = await response.text();
    let detail = "Export failed";
    try {
      detail = JSON.parse(text).detail || detail;
    } catch {
      detail = text || detail;
    }
    throw new ApiError(response.status, detail);
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
