/** Shared helpers for dashboard HTML pages. */
(function() {
  const path = (window.location.pathname || "").replace(/\/+$/, "") || "/";
  if (path === "/login" || path === "/set-password" || path === "/logout") {
    try {
      sessionStorage.clear();
    } catch (_) {}
  }
})();

function readCachedUser() {
  try {
    const data = sessionStorage.getItem("session_user");
    return data ? JSON.parse(data) : null;
  } catch (_) {
    return null;
  }
}

function writeCachedUser(user) {
  try {
    if (user) {
      sessionStorage.setItem("session_user", JSON.stringify(user));
    } else {
      sessionStorage.removeItem("session_user");
    }
  } catch (_) {}
}
function esc(s) {
  const d = document.createElement("div");
  d.textContent = s == null ? "" : String(s);
  return d.innerHTML;
}

/** Inline SVG icons (stroke style, 24x24 viewBox). */
const APP_ICON_SVGS = {
  shield:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3l8 3v6c0 5-3.5 9-8 9s-8-4-8-9V6l8-3z"></path></svg>',
  dashboard:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="8" height="8" rx="1.5"></rect><rect x="13" y="3" width="8" height="5" rx="1.5"></rect><rect x="13" y="10" width="8" height="11" rx="1.5"></rect><rect x="3" y="13" width="8" height="8" rx="1.5"></rect></svg>',
  "location-setup":
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 21s7-4.5 7-11a7 7 0 1 0-14 0c0 6.5 7 11 7 11z"></path><circle cx="12" cy="10" r="2.5"></circle></svg>',
  "camera-setup":
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 8h4l2-2h4l2 2h4v10H4V8z"></path><circle cx="12" cy="13" r="3.5"></circle></svg>',
  "user-management":
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="9" cy="8" r="3.5"></circle><path d="M3 20c0-3 2.7-5 6-5s6 2 6 5"></path><path d="M16 8.5a3 3 0 1 1 0 6"></path><path d="M19 20c0-2.2-1.6-4-4-4.5"></path></svg>',
  "violation-lookup":
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="6.5"></circle><path d="M20 20l-3.5-3.5"></path></svg>',
  "all-cameras":
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="2" y="7" width="9" height="7" rx="1.5"></rect><rect x="13" y="7" width="9" height="7" rx="1.5"></rect><path d="M6.5 7l1.5-2h3l1.5 2"></path><path d="M17.5 7l1.5-2h3l1.5 2"></path></svg>',
  refresh:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 12a8 8 0 1 1-2.3-5.6"></path><path d="M20 4v5h-5"></path></svg>',
  filter:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 5h16l-6.5 7.5V18l-3 2v-5.5L4 5z"></path></svg>',
  search:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="6.5"></circle><path d="M20 20l-3.5-3.5"></path></svg>',
  check:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"></path></svg>',
  clear:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="8"></circle><path d="M9 9l6 6M15 9l-6 6"></path></svg>',
  save:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 5h12l4 4v11H5V5z"></path><path d="M9 5v5h6V5"></path><path d="M9 17h6"></path></svg>',
  bookmark:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 4h10v16l-5-3.5L7 20V4z"></path></svg>',
  trash:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 7h16"></path><path d="M9 7V5h6v2"></path><path d="M7 7l1 13h8l1-13"></path></svg>',
  plus:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 5v14M5 12h14"></path></svg>',
  logout:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 7V5a2 2 0 0 1 2-2h5v18h-5a2 2 0 0 1-2-2v-2"></path><path d="M14 12H4"></path><path d="M7 9l-3 3 3 3"></path></svg>',
  user:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><circle cx="12" cy="8" r="4"></circle><path d="M5 20c0-3.5 3-6 7-6s7 2.5 7 6"></path></svg>',
  back:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 6l-6 6 6 6"></path></svg>',
  expand:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 4H4v5M15 4h5v5M9 20H4v-5M15 20h5v-5"></path></svg>',
};

function appIcon(name, extraClass) {
  const svg = APP_ICON_SVGS[name];
  if (!svg) return "";
  const cls = ["app-icon", extraClass].filter(Boolean).join(" ");
  return `<span class="${cls}">${svg}</span>`;
}

function ensureAppIconStyles() {
  if (document.getElementById("app-icon-styles")) return;
  const style = document.createElement("style");
  style.id = "app-icon-styles";
  style.textContent = `
    .app-icon {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
      width: 1.15rem;
      height: 1.15rem;
      color: #8b98a5;
    }
    .app-icon svg { width: 100%; height: 100%; display: block; }
    .app-icon-lg { width: 1.35rem; height: 1.35rem; }
    .brand-mark {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 1.5rem;
      height: 1.5rem;
      margin-right: 0.45rem;
      color: #00d4aa;
      vertical-align: -0.2rem;
    }
    .brand-mark svg { width: 100%; height: 100%; }
    #appSidebarNav .menu-link,
    #appSidebarNav .menu-btn {
      display: flex;
      align-items: center;
      gap: 0.65rem;
    }
    #appSidebarNav .menu-link .app-icon,
    #appSidebarNav .menu-btn .app-icon {
      color: #7d8da3;
    }
    #appSidebarNav .menu-link:hover .app-icon,
    #appSidebarNav .menu-btn:hover .app-icon,
    #appSidebarNav .menu-link.active .app-icon,
    #appSidebarNav .menu-btn.active .app-icon {
      color: #93c5fd;
    }
    #appSidebarNav .menu-link.active,
    #appSidebarNav .menu-btn.active {
      background: rgba(59, 130, 246, 0.2);
      border-color: rgba(59, 130, 246, 0.3);
      color: #fff;
    }
    .with-icon {
      display: inline-flex;
      align-items: center;
      gap: 0.42rem;
    }
    .with-icon .app-icon { color: currentColor; opacity: 0.9; }
  `;
  document.head.appendChild(style);
}

function decorateIconButtons(root) {
  const scope = root || document;
  scope.querySelectorAll("[data-icon]").forEach((el) => {
    if (el.dataset.iconDecorated === "1") return;
    const iconName = (el.getAttribute("data-icon") || "").trim();
    const iconHtml = appIcon(iconName);
    if (!iconHtml) return;
    el.classList.add("with-icon");
    el.insertAdjacentHTML("afterbegin", iconHtml);
    el.dataset.iconDecorated = "1";
  });
}

function initSidebarBrand() {
  const brand = document.querySelector(".brand h1");
  if (!brand || brand.querySelector(".brand-mark")) return;
  const title = brand.textContent.trim();
  brand.innerHTML = `<span class="brand-mark">${APP_ICON_SVGS.shield}</span>${esc(title)}`;
}

function renderSidebarNavItem(item, active, asButton) {
  const activeCls = active ? " active" : "";
  const icon = appIcon(item.icon || item.id);
  const label = `<span class="nav-label">${esc(item.label)}</span>`;
  const inner = `${icon}${label}`;
  if (asButton) {
    return `<button type="button" class="menu-btn${activeCls}" data-nav-id="${esc(item.id)}" data-view="${esc(item.view)}">${inner}</button>`;
  }
  return `<a class="menu-link${activeCls}" data-nav-id="${esc(item.id)}" href="${esc(item.href)}">${inner}</a>`;
}

/** Same sidebar on every page — activeId matches item id (e.g. "location-setup"). */
const APP_SIDEBAR_LINKS = [
  { id: "dashboard", label: "Dashboard", href: "/dashboard", icon: "dashboard" },
  { id: "location-setup", label: "Location & Zone Setup", href: "/location-setup", adminOnly: true, icon: "location-setup" },
  { id: "camera-setup", label: "Camera Setup", href: "/camera-setup", adminOnly: true, icon: "camera-setup" },
  { id: "user-management", label: "User Assignment", href: "/user-management", adminOnly: true, icon: "user-management" },
  { id: "violation-lookup", label: "Violation lookup", href: "/dashboard?view=violation-lookup", icon: "violation-lookup" },
  { id: "all-cameras", label: "All Cameras", href: "/dashboard?view=all-cameras", icon: "all-cameras" },
];

const PPE_SIDEBAR_LINKS = [
  { id: "dashboard", label: "Dashboard", href: "/dashboard", view: "dashboard-2", inApp: true, icon: "dashboard" },
  { id: "location-setup", label: "Location & Zone Setup", href: "/location-setup", adminOnly: true, icon: "location-setup" },
  { id: "camera-setup", label: "Camera Setup", href: "/camera-setup", adminOnly: true, icon: "camera-setup" },
  { id: "user-management", label: "User Assignment", href: "/user-management", adminOnly: true, icon: "user-management" },
  { id: "violation-lookup", label: "Violation lookup", href: "/dashboard?view=violation-lookup", view: "violation-lookup", inApp: true, icon: "violation-lookup" },
  { id: "all-cameras", label: "All Cameras", href: "/dashboard?view=all-cameras", view: "all-cameras", inApp: true, icon: "all-cameras" },
];

async function fetchSessionUser() {
  try {
    const res = await fetch("/api/me", { credentials: "same-origin", cache: "no-store" });
    if (res.status === 401) {
      redirectToLogin("session");
      return null;
    }
    return res.ok ? await res.json() : null;
  } catch (_) {
    return null;
  }
}

/** Redirect to login when the session is gone (browser closed cookie, deactivated user, etc.). */
function redirectToLogin(reason) {
  if (window.__loginRedirecting) return;
  window.__loginRedirecting = true;
  const next = encodeURIComponent(window.location.pathname + window.location.search);
  let url = "/login?next=" + next;
  if (reason) url += "&reason=" + encodeURIComponent(reason);
  window.location.href = url;
}

const LIVE_SYNC_INTERVAL_MS = 8000;
const LIVE_SYNC_STORAGE_KEY = "ppe_config_revision";
let _liveSyncRevision = null;
let _liveSyncTimer = null;
const _liveSyncCallbacks = [];
let _liveSyncInFlight = false;

async function checkLiveSync() {
  if (_liveSyncInFlight) return null;
  _liveSyncInFlight = true;
  try {
    const res = await fetch("/api/live-sync", {
      credentials: "same-origin",
      cache: "no-store",
    });
    if (res.status === 401) {
      redirectToLogin("session");
      return null;
    }
    if (res.status === 403) {
      const body = await res.json().catch(() => ({}));
      if (body && body.must_reset_password) {
        window.location.href = "/set-password";
        return null;
      }
    }
    if (!res.ok) return null;
    const data = await res.json();
    if (data && data.must_reset_password) {
      window.location.href = "/set-password";
      return null;
    }
    const rev = Number(data.revision);
    if (!Number.isFinite(rev)) return data;
    const prev = _liveSyncRevision;
    _liveSyncRevision = rev;
    try {
      localStorage.setItem(LIVE_SYNC_STORAGE_KEY, String(rev));
    } catch (_) {}
    if (prev != null && rev !== prev) {
      _liveSyncCallbacks.forEach((cb) => {
        try { cb(data); } catch (_) {}
      });
    }
    return data;
  } catch (_) {
    return null;
  } finally {
    _liveSyncInFlight = false;
  }
}

/**
 * Keep open pages in sync:
 * 1) Session out → redirect to login
 * 2) Browser refresh / tab focus → re-check session + config
 * 3) Admin save → revision bump → onConfigChange reloads page data
 */
function startLiveSync(onConfigChange) {
  if (typeof onConfigChange === "function") {
    _liveSyncCallbacks.push(onConfigChange);
  }
  if (_liveSyncTimer) return;
  const tick = () => { void checkLiveSync(); };
  tick();
  _liveSyncTimer = setInterval(tick, LIVE_SYNC_INTERVAL_MS);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") tick();
  });
  window.addEventListener("focus", tick);
  window.addEventListener("pageshow", (e) => {
    tick();
    if (e.persisted) {
      _liveSyncCallbacks.forEach((cb) => {
        try { cb({ revision: _liveSyncRevision, persisted: true }); } catch (_) {}
      });
    }
  });
  window.addEventListener("storage", (e) => {
    if (e.key !== LIVE_SYNC_STORAGE_KEY || e.newValue == null) return;
    const rev = Number(e.newValue);
    if (!Number.isFinite(rev)) return;
    if (_liveSyncRevision != null && rev !== _liveSyncRevision) {
      _liveSyncRevision = rev;
      _liveSyncCallbacks.forEach((cb) => {
        try { cb({ revision: rev, fromStorage: true }); } catch (_) {}
      });
    } else {
      _liveSyncRevision = rev;
    }
  });
}

/** Call after a successful admin save so other open tabs refresh quickly. */
function notifyConfigSaved() {
  void checkLiveSync().then((data) => {
    if (!data) return;
    try {
      localStorage.setItem(LIVE_SYNC_STORAGE_KEY, String(data.revision));
    } catch (_) {}
  });
}

/** Patch page fetch helpers: any 401 JSON API response sends the user to login. */
function installSessionFetchGuard() {
  if (window.__sessionFetchGuardInstalled) return;
  window.__sessionFetchGuardInstalled = true;
  const originalFetch = window.fetch.bind(window);
  window.fetch = async function guardedFetch(input, init) {
    const res = await originalFetch(input, init);
    try {
      const path = (window.location.pathname || "").replace(/\/+$/, "") || "/";
      if (path === "/login" || path === "/set-password") return res;
      const url = typeof input === "string" ? input : (input && input.url) || "";
      if (
        res.status === 401
        && /\/api\//.test(url)
        && !/\/api\/live-sync/.test(url)
      ) {
        redirectToLogin("session");
      }
    } catch (_) {}
    return res;
  };
}

installSessionFetchGuard();

function getSidebarCacheKey(isPpeSidebar) {
  return isPpeSidebar ? "ppe_sidebar_cache_v2" : "app_sidebar_cache_v2";
}

function readSidebarCache(isPpeSidebar) {
  try {
    const key = getSidebarCacheKey(isPpeSidebar);
    return sessionStorage.getItem(key) || "";
  } catch (_) {
    return "";
  }
}

function writeSidebarCache(isPpeSidebar, html) {
  try {
    const key = getSidebarCacheKey(isPpeSidebar);
    sessionStorage.setItem(key, html);
  } catch (_) {}
}

function renderSidebarMarkup(items, activeId, asButton) {
  return items
    .map((item) => renderSidebarNavItem(item, item.id === activeId, asButton === true ? !!item.inApp : asButton))
    .join("");
}

function hydrateSidebarNav(nav, html, activeId) {
  if (!nav) return;
  if (!html) return;
  nav.innerHTML = html;
  decorateIconButtons(nav);
  if (activeId) highlightSidebarNav(activeId);
}

async function initAppSidebar(activeId) {
  ensureAppIconStyles();
  initSidebarBrand();
  const nav = document.getElementById("appSidebarNav");
  if (!nav) return;

  const cachedHtml = readSidebarCache(false);
  if (cachedHtml) {
    hydrateSidebarNav(nav, cachedHtml, activeId);
  }

  const cachedUser = readCachedUser();
  if (cachedUser) {
    renderUserMenuDOM(cachedUser);
  }

  const me = await fetchSessionUser();
  if (!me) {
    writeCachedUser(null);
    if (!cachedHtml) return;
    ensureAppBreadcrumbNav();
    return;
  }
  writeCachedUser(me);

  const role = (me.role || "").toLowerCase();
  const isSystemAdmin = me.full_access === true || role === "system_admin";

  const items = APP_SIDEBAR_LINKS.filter((item) => !item.adminOnly || isSystemAdmin);
  const html = renderSidebarMarkup(items, activeId, false);
  if (html) {
    writeSidebarCache(false, html);
    hydrateSidebarNav(nav, html, activeId);
  }
  renderUserMenuDOM(me);
  ensureAppBreadcrumbNav();
}

function ppeViewToSidebarNavId(viewKey) {
  const map = {
    "dashboard-2": "dashboard",
    "violation-lookup": "violation-lookup",
    "all-cameras": "all-cameras",
    "camera-detail": "all-cameras",
  };
  return map[viewKey] || "dashboard";
}

/** Set the single active item in the app sidebar by nav id (e.g. "all-cameras"). */
function highlightSidebarNav(navId) {
  const id = (navId || "dashboard").trim() || "dashboard";
  window.__ppeSidebarNavId = id;
  document.querySelectorAll("#appSidebarNav .menu-link, #appSidebarNav .menu-btn").forEach((el) => {
    el.classList.toggle("active", el.getAttribute("data-nav-id") === id);
  });
}

/** Highlight the correct ppe.html sidebar item for the current in-app view. */
function highlightPpeSidebarFromUrl(viewKey) {
  let view = viewKey;
  if (!view && typeof window.__ppeActiveView === "string" && window.__ppeActiveView) {
    view = window.__ppeActiveView;
  }
  if (!view) {
    const urlView = new URLSearchParams(window.location.search).get("view");
    view = urlView || "dashboard-2";
  }
  highlightSidebarNav(ppeViewToSidebarNavId(view));
}

async function initPpeSidebar() {
  ensureAppIconStyles();
  initSidebarBrand();
  const nav = document.getElementById("appSidebarNav");
  if (!nav) return null;

  const cachedHtml = readSidebarCache(true);
  if (cachedHtml) {
    hydrateSidebarNav(nav, cachedHtml, null);
  }

  const cachedUser = readCachedUser();
  if (cachedUser) {
    renderUserMenuDOM(cachedUser);
  }

  const me = await fetchSessionUser();
  if (!me) {
    writeCachedUser(null);
    if (!cachedHtml) return null;
    highlightPpeSidebarFromUrl(window.__ppeActiveView);
    ensureAppBreadcrumbNav();
    return null;
  }
  writeCachedUser(me);

  const role = (me.role || "").toLowerCase();
  const isSystemAdmin = me.full_access === true || role === "system_admin";

  const items = PPE_SIDEBAR_LINKS.filter((item) => !item.adminOnly || isSystemAdmin);
  const html = renderSidebarMarkup(items, null, !!items.some((item) => item.inApp));
  if (html) {
    writeSidebarCache(true, html);
    nav.dataset.sidebarReady = "1";
    hydrateSidebarNav(nav, html, null);
  }

  highlightPpeSidebarFromUrl(window.__ppeActiveView);
  renderUserMenuDOM(me);
  ensureAppBreadcrumbNav();
  return me;
}

function ensureSidebarAccountStyles() {
  if (document.getElementById("sidebar-account-styles")) return;
  const style = document.createElement("style");
  style.id = "sidebar-account-styles";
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
    .sidebar {
      display: flex;
      flex-direction: column;
    }
    #appSidebarNav {
      flex: 1;
      min-height: 0;
      overflow-y: auto;
    }
    .sidebar-account {
      flex-shrink: 0;
      margin-top: auto;
      padding-top: 0.75rem;
      border-top: 1px solid rgba(255, 255, 255, 0.08);
      position: relative;
    }
    .sidebar-profile-menu {
      position: relative;
      padding: 0 0.35rem 0.35rem;
    }
    .sidebar-profile-btn {
      display: flex;
      align-items: center;
      gap: 0.65rem;
      width: 100%;
      padding: 0.45rem 0.4rem;
      border: 1px solid transparent;
      border-radius: 10px;
      background: transparent;
      color: var(--text, #e6edf3);
      cursor: pointer;
      text-align: left;
      font: inherit;
    }
    .sidebar-profile-btn:hover,
    .sidebar-profile-btn[aria-expanded="true"] {
      background: var(--hover-bg, #172233);
      border-color: var(--border, rgba(255, 255, 255, 0.06));
    }
    .sidebar-profile-avatar {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 2.1rem;
      height: 2.1rem;
      border-radius: 50%;
      border: 1px solid var(--line, #2a3647);
      background: var(--input-bg, #151f2e);
      color: var(--sidebar-link, #c5d3e6);
      flex-shrink: 0;
    }
    .sidebar-profile-avatar svg { width: 1.1rem; height: 1.1rem; }
    .sidebar-profile-name {
      font-size: 0.9rem;
      font-weight: 600;
      color: var(--text, #e6edf3);
      min-width: 0;
      flex: 1;
      word-break: break-word;
    }
    .sidebar-profile-panel {
      position: absolute;
      left: 0.35rem;
      right: 0.35rem;
      bottom: calc(100% + 0.35rem);
      background: var(--card, #1a2332);
      border: 1px solid var(--border, #30363d);
      border-radius: 10px;
      box-shadow: 0 -8px 24px rgba(0, 0, 0, 0.35);
      padding: 0.65rem 0.75rem;
      z-index: 40;
    }
    .sidebar-profile-panel.is-hidden { display: none; }
    .sidebar-profile-field {
      font-size: 0.78rem;
      color: var(--text, #c5d3e6);
      line-height: 1.35;
      margin-bottom: 0.35rem;
      word-break: break-word;
    }
    .sidebar-profile-field:last-of-type { margin-bottom: 0; }
    .sidebar-profile-label {
      display: block;
      font-size: 0.64rem;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--muted, #8b98a5);
      margin-bottom: 0.1rem;
    }
    .sidebar-profile-meta {
      font-size: 0.74rem;
      color: var(--muted, #8b98a5);
      margin-top: 0.45rem;
      padding-top: 0.45rem;
      border-top: 1px solid var(--line, #2a3647);
      line-height: 1.35;
    }
    .sidebar-logout-link {
      display: flex;
      align-items: center;
      gap: 0.65rem;
      color: #f85149 !important;
      margin-bottom: 0;
    }
    .sidebar-logout-link:hover {
      background: rgba(248, 81, 73, 0.12);
      border-color: rgba(248, 81, 73, 0.25);
    }
    .sidebar-logout-link .app-icon { color: #f85149; }
    @media (min-width: 1025px) {
      body .app:has(.sidebar) {
        display: block;
      }
      body .sidebar {
        position: fixed;
        top: 0;
        left: 0;
        width: 250px;
        height: 100vh;
        z-index: 35;
        overflow: hidden;
      }
      body .app:has(.sidebar) > .main {
        margin-left: 250px;
        width: calc(100% - 250px);
        min-height: 100vh;
      }
    }
  `;
  document.head.appendChild(style);
}

function ensureSidebarAccountRoot() {
  const aside = document.querySelector(".sidebar");
  if (!aside) return null;
  let root = aside.querySelector("#sidebarAccountRoot");
  if (!root) {
    root = document.createElement("div");
    root.id = "sidebarAccountRoot";
    root.className = "sidebar-account";
    aside.appendChild(root);
  }
  return root;
}

function closeSidebarProfilePanel() {
  const panel = document.getElementById("sidebarProfilePanel");
  const btn = document.getElementById("sidebarProfileBtn");
  if (panel) panel.classList.add("is-hidden");
  if (btn) btn.setAttribute("aria-expanded", "false");
}

function bindSidebarProfileEvents() {
  const root = document.getElementById("sidebarAccountRoot");
  if (!root || root.dataset.profileBound === "1") return;
  root.dataset.profileBound = "1";
  root.addEventListener("click", (e) => {
    const btn = e.target.closest("#sidebarProfileBtn");
    if (!btn) return;
    e.stopPropagation();
    const panel = document.getElementById("sidebarProfilePanel");
    if (!panel) return;
    const open = panel.classList.contains("is-hidden");
    if (open) {
      panel.classList.remove("is-hidden");
      btn.setAttribute("aria-expanded", "true");
    } else {
      closeSidebarProfilePanel();
    }
  });
  document.addEventListener("click", (e) => {
    if (!e.target.closest("#sidebarAccountRoot")) closeSidebarProfilePanel();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeSidebarProfilePanel();
  });
}

function renderUserMenuDOM(me) {
  const root = ensureSidebarAccountRoot();
  if (!root) return;
  ensureSidebarAccountStyles();
  ensureAppIconStyles();

  const displayName = (me.name || me.username || me.email || "User").trim() || "User";
  const email = (me.email || "—").trim() || "—";
  const username = (me.username || "—").trim() || "—";
  const roleLabel = (me.role_label || me.role || "").trim();
  const scopeLabel = (me.scope_label || (me.full_access ? "All sites" : "")).trim();
  let metaLine = roleLabel;
  if (scopeLabel) metaLine = metaLine ? `${roleLabel} · ${scopeLabel}` : scopeLabel;

  root.innerHTML = `
    <div class="sidebar-profile-menu">
      <button type="button" class="sidebar-profile-btn" id="sidebarProfileBtn" aria-expanded="false" aria-controls="sidebarProfilePanel" title="Account">
        <span class="sidebar-profile-avatar" aria-hidden="true">${APP_ICON_SVGS.user}</span>
        <span class="sidebar-profile-name">${esc(displayName)}</span>
      </button>
      <div class="sidebar-profile-panel is-hidden" id="sidebarProfilePanel" role="region" aria-label="Account details">
        <div class="sidebar-profile-field">
          <span class="sidebar-profile-label">Email</span>
          ${esc(email)}
        </div>
        <div class="sidebar-profile-field">
          <span class="sidebar-profile-label">Username</span>
          ${esc(username)}
        </div>
        ${metaLine ? `<div class="sidebar-profile-meta">${esc(metaLine)}</div>` : ""}
      </div>
    </div>
    <a class="menu-link sidebar-logout-link with-icon" href="/logout" data-icon="logout">Logout</a>
  `;
  decorateIconButtons(root);
  bindSidebarProfileEvents();

  const legacyTopMenu = document.getElementById("userMenuRoot");
  if (legacyTopMenu) legacyTopMenu.remove();
}

/** Sidebar account block: profile details and logout. */
async function initUserMenu(me) {
  const root = ensureSidebarAccountRoot();
  if (!root) return null;
  
  if (!me) {
    const cached = readCachedUser();
    if (cached) {
      renderUserMenuDOM(cached);
    }
    me = await fetchSessionUser();
  }
  if (!me) {
    writeCachedUser(null);
    return null;
  }

  writeCachedUser(me);
  renderUserMenuDOM(me);
  return me;
}

/* ── App breadcrumbs + browser history (File Explorer style) ── */

const APP_PAGE_CRUMBS = {
  dashboard: { label: "Dashboard", href: "/dashboard" },
  "location-setup": { label: "Location & Zone Setup", href: "/location-setup" },
  "camera-setup": { label: "Camera Setup", href: "/camera-setup" },
  "user-management": { label: "User Assignment", href: "/user-management" },
  "all-cameras": { label: "All Cameras", href: "/dashboard?view=all-cameras" },
  "violation-lookup": { label: "Violation lookup", href: "/dashboard?view=violation-lookup" },
};

function ensureBreadcrumbStyles() {
  if (document.getElementById("app-breadcrumb-styles")) return;
  const style = document.createElement("style");
  style.id = "app-breadcrumb-styles";
  style.textContent = `
    .app-breadcrumbs {
      display: flex; flex-wrap: wrap; align-items: center; gap: 0.15rem 0.35rem;
      margin: 0.35rem 0 0.85rem; padding: 0.45rem 0.65rem;
      border: 1px solid var(--border, #30363d); border-radius: 8px;
      background: rgba(0, 0, 0, 0.18); font-size: 0.84rem; line-height: 1.4;
    }
    .app-breadcrumbs.hidden { display: none !important; }
    .breadcrumb-item { display: inline-flex; align-items: center; gap: 0.35rem; }
    .breadcrumb-sep { color: var(--muted, #8b98a5); user-select: none; }
    .breadcrumb-link {
      background: none; border: none; padding: 0; margin: 0; font: inherit;
      color: var(--accent, #00d4aa); cursor: pointer; text-decoration: none;
    }
    .breadcrumb-link:hover { text-decoration: underline; }
    .breadcrumb-current { color: var(--text, #e6edf3); font-weight: 600; }
  `;
  document.head.appendChild(style);
}

function renderBreadcrumbs(container, items) {
  ensureBreadcrumbStyles();
  const el = typeof container === "string" ? document.getElementById(container) : container;
  if (!el) return;
  if (!items || !items.length) { el.innerHTML = ""; el.classList.add("hidden"); return; }
  el.classList.remove("hidden");
  el.innerHTML = items.map((item, i) => {
    const isLast = i === items.length - 1;
    const active = !!(item.active || (isLast && !item.onClick && !item.href));
    let inner;
    if (active) inner = `<span class="breadcrumb-current">${esc(item.label)}</span>`;
    else if (item.href) inner = `<a class="breadcrumb-link" href="${esc(item.href)}">${esc(item.label)}</a>`;
    else inner = `<button type="button" class="breadcrumb-link" data-bc-index="${i}">${esc(item.label)}</button>`;
    const sep = isLast ? "" : `<span class="breadcrumb-sep" aria-hidden="true">›</span>`;
    return `<span class="breadcrumb-item">${inner}${sep}</span>`;
  }).join("");
  el.querySelectorAll("button.breadcrumb-link").forEach(btn => {
    const idx = parseInt(btn.getAttribute("data-bc-index"), 10);
    const item = items[idx];
    if (item && typeof item.onClick === "function") btn.addEventListener("click", item.onClick);
  });
}

function ensureAppBreadcrumbNav() {
  let nav = document.getElementById("appBreadcrumbs");
  if (nav) return nav;
  const topbar = document.querySelector(".main > .app-topbar, .main > .topbar");
  if (!topbar) return null;
  nav = document.createElement("nav");
  nav.id = "appBreadcrumbs";
  nav.className = "app-breadcrumbs";
  nav.setAttribute("aria-label", "Breadcrumb");
  topbar.insertAdjacentElement("afterend", nav);
  return nav;
}

function updateAppBreadcrumbs(items) {
  const nav = ensureAppBreadcrumbNav();
  if (nav) renderBreadcrumbs(nav, items);
}

function appBreadcrumbDashboardLink() {
  return { label: APP_PAGE_CRUMBS.dashboard.label, href: APP_PAGE_CRUMBS.dashboard.href };
}

/** Dashboard › Page › optional drill-down extras. */
function buildStaticPageBreadcrumbs(pageKey, extras, pageOnClick) {
  const page = APP_PAGE_CRUMBS[pageKey];
  const items = [appBreadcrumbDashboardLink()];
  const tail = extras || [];
  if (pageKey === "dashboard") {
    items[0].active = !tail.length;
  } else if (page) {
    const crumb = { label: page.label, active: !tail.length };
    if (pageOnClick) crumb.onClick = pageOnClick;
    else crumb.href = page.href;
    items.push(crumb);
  }
  tail.forEach((ex, i) => {
    items.push({ ...ex, active: ex.active !== undefined ? ex.active : i === tail.length - 1 });
  });
  return items;
}

function appNavPath(pathname, params) {
  const url = new URL(pathname, window.location.origin);
  const p = params || {};
  Object.keys(p).forEach(k => {
    const v = p[k];
    if (v == null || v === "") url.searchParams.delete(k);
    else url.searchParams.set(k, String(v));
  });
  const qs = url.searchParams.toString();
  return url.pathname + (qs ? "?" + qs : "");
}

function appNavPush(pathname, params, state, replace) {
  const path = typeof pathname === "string" && pathname.includes("?")
    ? pathname
    : appNavPath(pathname || window.location.pathname, params);
  const st = state || {};
  if (replace) history.replaceState(st, "", path);
  else history.pushState(st, "", path);
}

function initAppNavPopstate(handler) {
  if (window.__appNavPopstateBound) return;
  window.__appNavPopstateBound = true;
  window.addEventListener("popstate", () => {
    window.__appNavFromPopstate = true;
    try { handler(); } finally { window.__appNavFromPopstate = false; }
  });
}

function appNavShouldPush() {
  return !window.__appNavFromPopstate;
}
