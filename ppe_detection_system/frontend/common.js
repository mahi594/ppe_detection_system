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
