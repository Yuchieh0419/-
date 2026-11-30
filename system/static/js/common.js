// 共用函式:api() 呼叫、esc() 防 XSS、toast() 提示、導覽列
async function api(url, method = "GET", data) {
  let res;
  try {
    res = await fetch(url, {
      method,
      headers: data ? { "Content-Type": "application/json" } : {},
      body: data ? JSON.stringify(data) : undefined,
    });
  } catch (e) {
    throw new Error("無法連線到伺服器");
  }
  let json = null;
  try { json = await res.json(); } catch (e) { /* 空回應 */ }
  if (!res.ok) {
    const err = new Error((json && json.error) || "伺服器發生錯誤,請稍後再試");
    err.status = res.status;
    err.data = json;
    throw err;
  }
  return json;
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function toast(msg, ok = true) {
  let box = document.getElementById("toast");
  if (!box) { box = document.createElement("div"); box.id = "toast"; document.body.appendChild(box); }
  const d = document.createElement("div");
  d.className = ok ? "ok" : "bad";
  d.textContent = msg;
  box.appendChild(d);
  setTimeout(() => d.remove(), 3500);
}

function badge(status) { return `<span class="badge b-${esc(status)}">${esc(status)}</span>`; }

function cardImg(r) {
  return r.image_url ? `<div class="img" style="background-image:url('${esc(r.image_url)}')"></div>` : `<div class="img">🍽️</div>`;
}

function restaurantCard(r) {
  return `<a class="card" href="/restaurant.html?id=${r.id}">${cardImg(r)}<div class="info">
    <h3>${esc(r.name)}</h3><span class="tag">${esc(r.category)}</span>
    <div class="muted">📍 ${esc(r.address)}</div><div class="muted">🕒 ${esc(r.open_hours || "未提供")}</div></div></a>`;
}

let currentUser = null;
async function loadUser() {
  try { currentUser = await api("/api/me"); } catch (e) { currentUser = null; }
  return currentUser;
}

// need: "login" | "admin" | undefined
async function initNav(need) {
  await loadUser();
  if (need && !currentUser) {
    location.href = "/login.html?next=" + encodeURIComponent(location.pathname + location.search);
    return null;
  }
  if (need === "admin" && currentUser.role !== "admin") {
    toast("需要管理員權限", false);
    setTimeout(() => (location.href = "/"), 1200);
    return null;
  }
  const u = currentUser;
  let html = `<a class="brand" href="/">🍴 美味訂位</a><a href="/restaurants.html">餐廳列表</a>`;
  if (!u) html += `<a href="/login.html">登入 / 註冊</a>`;
  else {
    html += u.role === "admin" ? `<a href="/admin.html">管理後台</a>` : `<a href="/my.html">我的訂位</a>`;
    html += `<span>${esc(u.name)}</span><button id="logout">登出</button>`;
  }
  const nav = document.createElement("nav");
  nav.innerHTML = html;
  document.body.prepend(nav);
  const lo = document.getElementById("logout");
  if (lo) lo.onclick = async () => { await api("/api/logout", "POST"); location.href = "/"; };
  return u;
}

function adminSubnav(active) {
  const items = [["admin.html", "訂位管理"], ["admin_queue.html", "候位管理"], ["admin_restaurants.html", "餐廳管理"]];
  return `<div class="subnav">${items.map(([h, t]) => `<a class="btn ${h === active ? "" : "light"}" href="/${h}">${t}</a>`).join("")}</div>`;
}

const PHONE_RE = /^[0-9+\-() ]{8,20}$/;
const qs = k => new URLSearchParams(location.search).get(k);
const todayStr = () => { const d = new Date(); d.setMinutes(d.getMinutes() - d.getTimezoneOffset()); return d.toISOString().slice(0, 10); };

async function run(btn, fn) {
  btn.disabled = true;
  try { await fn(); } catch (e) { toast(e.message, false); } finally { btn.disabled = false; }
}
