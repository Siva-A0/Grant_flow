/**
 * app.js – Shared frontend utilities for Grant AI Agent
 * -------------------------------------------------------
 * Provides:
 *   - API wrapper (api.get / api.post)
 *   - Auth helpers (getUser / setUser / clearUser)
 *   - UI notification helper (showAlert)
 *   - Navigation guard (requireAuth)
 */

const API_BASE = "http://localhost:5000";

// ── API helpers ───────────────────────────────────────────────────────────────

const api = {
  async get(path) {
    const res = await fetch(API_BASE + path, {
      credentials: "include",
      headers: { "Content-Type": "application/json" },
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Request failed");
    return data;
  },

  async post(path, body = {}) {
    const res = await fetch(API_BASE + path, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Request failed");
    return data;
  },
};

// ── Auth state (localStorage) ─────────────────────────────────────────────────

function getUser() {
  try {
    return JSON.parse(localStorage.getItem("grantai_user") || "null");
  } catch { return null; }
}

function setUser(userData) {
  localStorage.setItem("grantai_user", JSON.stringify(userData));
}

function clearUser() {
  localStorage.removeItem("grantai_user");
}

function requireAuth() {
  const user = getUser();
  if (!user) {
    window.location.href = "login.html";
    return false;
  }
  return user;
}

// ── Notification ──────────────────────────────────────────────────────────────

/**
 * Shows an alert inside the element with id="alert-container".
 * @param {string} message
 * @param {'success'|'error'|'info'} type
 * @param {number} duration  auto-dismiss ms (0 = no auto-dismiss)
 */
function showAlert(message, type = "info", duration = 4000) {
  const container = document.getElementById("alert-container");
  if (!container) return;
  container.innerHTML = `<div class="alert alert-${type}">${message}</div>`;
  if (duration > 0) {
    setTimeout(() => { container.innerHTML = ""; }, duration);
  }
}

// ── Format currency ───────────────────────────────────────────────────────────

function formatCurrency(amount) {
  if (!amount) return "—";
  if (amount >= 1_000_000) return "$" + (amount / 1_000_000).toFixed(1) + "M";
  if (amount >= 1_000)     return "$" + (amount / 1_000).toFixed(0) + "K";
  return "$" + amount;
}

// ── Format date ───────────────────────────────────────────────────────────────

function formatDate(dateStr) {
  if (!dateStr) return "—";
  const d = new Date(dateStr);
  return d.toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" });
}

// ── Days remaining util ───────────────────────────────────────────────────────

function daysUntil(dateStr) {
  if (!dateStr) return null;
  const diff = new Date(dateStr) - new Date();
  return Math.ceil(diff / (1000 * 60 * 60 * 24));
}

// ── Highlight nav link based on current page ──────────────────────────────────

function highlightNav() {
  const current = window.location.pathname.split("/").pop();
  document.querySelectorAll(".nav-links a").forEach(a => {
    const href = a.getAttribute("href");
    if (href === current) a.classList.add("active");
  });
}

// ── Logout ────────────────────────────────────────────────────────────────────

async function logout() {
  try { await api.post("/logout"); } catch (_) {}
  clearUser();
  window.location.href = "index.html";
}

// ── On DOM Ready ──────────────────────────────────────────────────────────────

document.addEventListener("DOMContentLoaded", () => {
  highlightNav();

  // Wire up logout button if present
  document.querySelectorAll("[data-logout]").forEach(el => {
    el.addEventListener("click", (e) => { e.preventDefault(); logout(); });
  });
});
