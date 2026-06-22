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
  { id: "location-setup", label: "1) Location & Area Setup", href: "/location-setup", adminOnly: true },
  { id: "camera-setup", label: "2) Camera Setup", href: "/camera-setup", adminOnly: true },
  { id: "user-management", label: "3) User Assignment", href: "/user-management", adminOnly: true },
  { id: "violation-lookup", label: "4) Violation lookup", href: "/dashboard-v2?view=violation-lookup" },
  { id: "all-cameras", label: "5) All Cameras", href: "/dashboard-v2?view=all-cameras" },
  { id: "logout", label: "6) Logout", href: "/logout" },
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
    { id: "location-setup", label: "1) Location & Area Setup", href: "/location-setup", adminOnly: true },
    { id: "camera-setup", label: "2) Camera Setup", href: "/camera-setup", adminOnly: true },
    { id: "user-management", label: "3) User Assignment", href: "/user-management", adminOnly: true },
    { id: "violation-lookup", label: "4) Violation lookup", href: "/dashboard-v2?view=violation-lookup", view: "violation-lookup", inApp: true },
    { id: "all-cameras", label: "5) All Cameras", href: "/dashboard-v2?view=all-cameras", view: "all-cameras", inApp: true },
    { id: "logout", label: "6) Logout", href: "/logout" },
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
}
