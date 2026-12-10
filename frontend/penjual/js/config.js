"use strict";
window.API_BASE = "";
window.api = async function api(url, options = {}) {
  const response = await fetch(window.API_BASE + url, {
    credentials: "same-origin",
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {})
    }
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401 && !url.includes("/login")) {
      window.location.href = "../index.html";
    }
    throw new Error(payload.message || payload.detail || `Permintaan gagal (${response.status})`);
  }
  return payload;
};
