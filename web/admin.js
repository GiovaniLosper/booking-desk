const $ = id => document.getElementById(id);
const money = c => "R " + (c / 100).toFixed(2).replace(/\B(?=(\d{3})+(?!\d))/g, " ");
let bookings = [], selected = null;

const el = (tag, props = {}, ...kids) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...kids);
  return node;
};

async function api(path, body) {
  const res = await fetch(path, body && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const data = await res.json();
  if (!res.ok) throw Object.assign(new Error(data.error), { status: res.status });
  return data;
}

function showLogin() {
  $("login").hidden = false; $("admin").hidden = true; $("logout").hidden = true;
  $("password").focus();
}

function render() {
  $("login").hidden = true; $("admin").hidden = false; $("logout").hidden = false;
  const waiting = bookings.filter(b => b.status === "pending").length;
  $("count").textContent = `${waiting} waiting for a decision`;
  if (!bookings.some(b => b.id === selected)) selected = bookings[0]?.id ?? null;
  $("list").replaceChildren(...bookings.map(b => {
    const button = el("button", { type: "button", className: b.status },
      el("b", { textContent: b.name }), el("em", { textContent: b.clash ? "date clash" : b.status }),
      el("small", { textContent: `${b.day} · ${b.service_name}` }));
    button.setAttribute("aria-current", b.id === selected);
    button.addEventListener("click", () => { selected = b.id; $("status").textContent = ""; render(); });
    return el("li", {}, button);
  }));
  const b = bookings.find(x => x.id === selected);
  $("detail").hidden = !b;
  if (!b) return;
  $("badge").className = "badge " + b.status; $("badge").textContent = b.status;
  $("who").textContent = b.name;
  $("meta").textContent = `${b.reference} · ${b.email} · ${b.service_name} · ${b.day} · ${b.hours} hours`;
  $("clientNotes").textContent = b.notes || "No notes from the client.";
  $("breakdown").replaceChildren(...[...b.lines, ["Estimate shown to client", b.estimate]].map(([label, amount]) =>
    el("li", {}, el("span", { textContent: label }), el("span", { textContent: money(amount) }))));
  const open = b.status === "pending";
  $("amount").value = (b.quote / 100).toFixed(2);
  $("message").value = b.message;
  $("amount").readOnly = $("message").readOnly = !open;
  $("approve").disabled = !open || b.clash; $("decline").disabled = !open;
  if (b.clash && !$("status").textContent) $("status").textContent = "Another job is already approved for this date. Decline, or arrange a new date with the client.";
}

async function decide(approve) {
  $("approve").disabled = $("decline").disabled = true;
  try {
    const data = await api("/api/decide", { id: selected, approve, quote: Math.round(Number($("amount").value) * 100), message: $("message").value });
    bookings = data.bookings; $("status").textContent = ""; render();
  } catch (error) {
    if (error.status === 401) return showLogin();
    $("approve").disabled = $("decline").disabled = false;
    $("status").textContent = error.message;
  }
}

async function load() {
  try { bookings = (await api("/api/bookings")).bookings; render(); }
  catch (error) { if (error.status === 401) showLogin(); else $("loginError").textContent = error.message; }
}

$("login").addEventListener("submit", async event => {
  event.preventDefault();
  try { await api("/api/login", { password: $("password").value }); $("password").value = ""; $("loginError").textContent = ""; load(); }
  catch (error) { $("loginError").textContent = error.message; }
});
$("logout").addEventListener("click", async () => { await api("/api/logout", {}).catch(() => {}); bookings = []; showLogin(); });
$("approve").addEventListener("click", () => decide(true));
$("decline").addEventListener("click", () => decide(false));
load();
