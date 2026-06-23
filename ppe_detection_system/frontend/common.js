/** Shared helpers for dashboard HTML pages. */
function esc(s) {
  const d = document.createElement("div");
  d.textContent = s == null ? "" : String(s);
  return d.innerHTML;
}

async function parseApiResponse(res) {
  const text = await res.text();
  let data = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch (_) {}
  return { data, text, html404: res.status === 404 && /<html/i.test(text) };
}

/** Same sidebar on every page — activeId matches item id (e.g. "location-setup"). */
const APP_SIDEBAR_LINKS = [
  { id: "dashboard", label: "Dashboard", href: "/dashboard-v2" },
  { id: "location-setup", label: "Location & Area Setup", href: "/location-setup", adminOnly: true },
  { id: "camera-setup", label: "Camera Setup", href: "/camera-setup", adminOnly: true },
  { id: "user-management", label: "User Assignment", href: "/user-management", adminOnly: true },
  { id: "violation-lookup", label: "Violation lookup", href: "/dashboard-v2?view=violation-lookup" },
  { id: "all-cameras", label: "All Cameras", href: "/dashboard-v2?view=all-cameras" },
];

async function initAppSidebar(activeId) {
  const nav = document.getElementById("appSidebarNav");
  if (!nav) return;

  let isSystemAdmin = false;
  try {
    const res = await fetch("/api/me", { credentials: "same-origin" });
    if (res.status === 401) {
      window.location.href = "/login";
      return;
    }
    if (res.ok) {
      const me = await res.json();
      const role = (me.role || "").toLowerCase();
      isSystemAdmin = me.full_access === true || role === "system_admin";
    }
  } catch (_) {}

  const items = APP_SIDEBAR_LINKS.filter((item) => !item.adminOnly || isSystemAdmin);
  nav.innerHTML = items
    .map((item) => {
      const active = item.id === activeId ? " active" : "";
      return `<a class="menu-link${active}" href="${esc(item.href)}">${esc(item.label)}</a>`;
    })
    .join("");
  await initUserMenu();
}

/** Highlight the correct ppe.html sidebar item from the URL ?view= param. */
function highlightPpeSidebarFromUrl() {
  const params = new URLSearchParams(window.location.search);
  const view = params.get("view") || "dashboard-2";
  const map = {
    "dashboard-2": "dashboard",
    "violation-lookup": "violation-lookup",
    "all-cameras": "all-cameras",
    "camera-detail": "all-cameras",
  };
  const activeId = map[view] || "dashboard";
  document.querySelectorAll("#appSidebarNav .menu-link, #appSidebarNav .menu-btn").forEach((el) => {
    el.classList.toggle("active", el.getAttribute("data-nav-id") === activeId);
  });
}

async function initPpeSidebar() {
  const nav = document.getElementById("appSidebarNav");
  if (!nav) return;

  let isSystemAdmin = false;
  try {
    const res = await fetch("/api/me", { credentials: "same-origin" });
    if (res.status === 401) {
      window.location.href = "/login";
      return;
    }
    if (res.ok) {
      const me = await res.json();
      const role = (me.role || "").toLowerCase();
      isSystemAdmin = me.full_access === true || role === "system_admin";
    }
  } catch (_) {}

  const items = [
    { id: "dashboard", label: "Dashboard", href: "/dashboard-v2", view: "dashboard-2", inApp: true },
    { id: "location-setup", label: "Location & Area Setup", href: "/location-setup", adminOnly: true },
    { id: "camera-setup", label: "Camera Setup", href: "/camera-setup", adminOnly: true },
    { id: "user-management", label: "User Assignment", href: "/user-management", adminOnly: true },
    { id: "violation-lookup", label: "Violation lookup", href: "/dashboard-v2?view=violation-lookup", view: "violation-lookup", inApp: true },
    { id: "all-cameras", label: "All Cameras", href: "/dashboard-v2?view=all-cameras", view: "all-cameras", inApp: true },
  ].filter((item) => !item.adminOnly || isSystemAdmin);

  nav.innerHTML = items
    .map((item) => {
      if (item.inApp) {
        return `<button type="button" class="menu-btn" data-nav-id="${esc(item.id)}" data-view="${esc(item.view)}">${esc(item.label)}</button>`;
      }
      return `<a class="menu-link" data-nav-id="${esc(item.id)}" href="${esc(item.href)}">${esc(item.label)}</a>`;
    })
    .join("");

  highlightPpeSidebarFromUrl();
  await initUserMenu();
}

function ensureUserMenuStyles() {
  if (document.getElementById("user-menu-styles")) return;
  const style = document.createElement("style");
  style.id = "user-menu-styles";
  style.textContent = `
    .app-topbar {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 0.8rem;
      flex-wrap: wrap;
      margin-bottom: 1rem;
    }
    .app-topbar h2 { margin: 0; font-size: 1.35rem; }
    .user-menu { position: relative; }
    .user-menu-btn {
      width: 2.35rem;
      height: 2.35rem;
      border-radius: 50%;
      border: 1px solid #2a3647;
      background: #151f2e;
      color: #c5d3e6;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      padding: 0;
    }
    .user-menu-btn:hover,
    .user-menu-btn[aria-expanded="true"] {
      background: #1b2737;
      border-color: rgba(0, 212, 170, 0.45);
      color: #fff;
    }
    .user-menu-btn svg { width: 1.15rem; height: 1.15rem; }
    .user-menu-dropdown {
      position: absolute;
      right: 0;
      top: calc(100% + 0.45rem);
      min-width: 15rem;
      background: #1a2332;
      border: 1px solid #30363d;
      border-radius: 10px;
      box-shadow: 0 12px 28px rgba(0, 0, 0, 0.45);
      padding: 0.45rem 0;
      z-index: 1200;
    }
    .user-menu-dropdown.is-hidden { display: none; }
    .user-menu-meta {
      padding: 0.55rem 0.85rem;
      font-size: 0.84rem;
      color: #e6edf3;
      border-bottom: 1px solid #2a3647;
    }
    .user-menu-meta:last-of-type { border-bottom: none; }
    .user-menu-label {
      display: block;
      font-size: 0.68rem;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: #8b98a5;
      margin-bottom: 0.2rem;
    }
    .user-menu-logout {
      display: block;
      padding: 0.65rem 0.85rem;
      color: #f85149;
      text-decoration: none;
      font-size: 0.88rem;
      border-top: 1px solid #2a3647;
    }
    .user-menu-logout:hover { background: #252d3a; }
  `;
  document.head.appendChild(style);
}

function closeUserMenuDropdown() {
  const dropdown = document.getElementById("userMenuDropdown");
  const btn = document.getElementById("userMenuBtn");
  if (dropdown) dropdown.classList.add("is-hidden");
  if (btn) btn.setAttribute("aria-expanded", "false");
}

function bindUserMenuEvents() {
  const root = document.getElementById("userMenuRoot");
  if (!root || root.dataset.bound === "1") return;
  root.dataset.bound = "1";
  root.addEventListener("click", (e) => {
    const btn = e.target.closest("#userMenuBtn");
    if (btn) {
      e.stopPropagation();
      const dropdown = document.getElementById("userMenuDropdown");
      if (!dropdown) return;
      const open = dropdown.classList.contains("is-hidden");
      if (open) {
        dropdown.classList.remove("is-hidden");
        btn.setAttribute("aria-expanded", "true");
      } else {
        closeUserMenuDropdown();
      }
      return;
    }
  });
  document.addEventListener("click", () => closeUserMenuDropdown());
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeUserMenuDropdown();
  });
}

/** Top-right account menu: email, username, logout. */
async function initUserMenu(me) {
  const root = document.getElementById("userMenuRoot");
  if (!root) return null;
  ensureUserMenuStyles();
  if (!me) {
    try {
      const res = await fetch("/api/me", { credentials: "same-origin" });
      if (res.status === 401) {
        window.location.href = "/login";
        return null;
      }
      me = res.ok ? await res.json() : null;
    } catch (_) {
      me = null;
    }
  }
  if (!me) return null;
  const email = (me.email || "—").trim() || "—";
  const username = (me.username || "—").trim() || "—";
  root.innerHTML = `
    <div class="user-menu">
      <button type="button" class="user-menu-btn" id="userMenuBtn" aria-haspopup="true" aria-expanded="false" title="Account">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">
          <circle cx="12" cy="8" r="4"></circle>
          <path d="M5 20c0-3.5 3-6 7-6s7 2.5 7 6"></path>
        </svg>
      </button>
      <div class="user-menu-dropdown is-hidden" id="userMenuDropdown" role="menu">
        <div class="user-menu-meta">
          <span class="user-menu-label">Email</span>
          <span>${esc(email)}</span>
        </div>
        <div class="user-menu-meta">
          <span class="user-menu-label">Username</span>
          <span>${esc(username)}</span>
        </div>
        <a class="user-menu-logout" href="/logout" role="menuitem">Logout</a>
      </div>
    </div>
  `;
  bindUserMenuEvents();
  return me;
}
