/** Shared helpers for dashboard HTML pages. */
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
  { id: "dashboard", label: "Dashboard", href: "/dashboard-v2", icon: "dashboard" },
  { id: "location-setup", label: "Location & Area Setup", href: "/location-setup", adminOnly: true, icon: "location-setup" },
  { id: "camera-setup", label: "Camera Setup", href: "/camera-setup", adminOnly: true, icon: "camera-setup" },
  { id: "user-management", label: "User Assignment", href: "/user-management", adminOnly: true, icon: "user-management" },
  { id: "violation-lookup", label: "Violation lookup", href: "/dashboard-v2?view=violation-lookup", icon: "violation-lookup" },
  { id: "all-cameras", label: "All Cameras", href: "/dashboard-v2?view=all-cameras", icon: "all-cameras" },
];

const PPE_SIDEBAR_LINKS = [
  { id: "dashboard", label: "Dashboard", href: "/dashboard-v2", view: "dashboard-2", inApp: true, icon: "dashboard" },
  { id: "location-setup", label: "Location & Area Setup", href: "/location-setup", adminOnly: true, icon: "location-setup" },
  { id: "camera-setup", label: "Camera Setup", href: "/camera-setup", adminOnly: true, icon: "camera-setup" },
  { id: "user-management", label: "User Assignment", href: "/user-management", adminOnly: true, icon: "user-management" },
  { id: "violation-lookup", label: "Violation lookup", href: "/dashboard-v2?view=violation-lookup", view: "violation-lookup", inApp: true, icon: "violation-lookup" },
  { id: "all-cameras", label: "All Cameras", href: "/dashboard-v2?view=all-cameras", view: "all-cameras", inApp: true, icon: "all-cameras" },
];

async function initAppSidebar(activeId) {
  ensureAppIconStyles();
  initSidebarBrand();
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
    .map((item) => renderSidebarNavItem(item, item.id === activeId, false))
    .join("");
  decorateIconButtons(document);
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
  ensureAppIconStyles();
  initSidebarBrand();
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

  const items = PPE_SIDEBAR_LINKS.filter((item) => !item.adminOnly || isSystemAdmin);
  nav.innerHTML = items
    .map((item) => renderSidebarNavItem(item, false, !!item.inApp))
    .join("");

  highlightPpeSidebarFromUrl();
  decorateIconButtons(document);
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
      display: flex;
      align-items: center;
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
  ensureAppIconStyles();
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
        ${APP_ICON_SVGS.user}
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
        <a class="user-menu-logout with-icon" href="/logout" role="menuitem" data-icon="logout">Logout</a>
      </div>
    </div>
  `;
  decorateIconButtons(root);
  bindUserMenuEvents();
  return me;
}
