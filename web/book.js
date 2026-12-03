const $ = id => document.getElementById(id);
const money = c => "R " + (c / 100).toFixed(2).replace(/\B(?=(\d{3})+(?!\d))/g, " ");
let catalogue, latest = 0;

const el = (tag, props = {}, ...kids) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...kids);
  return node;
};

async function api(path, body) {
  const res = await fetch(path, body && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error);
  return data;
}

const choice = () => ({
  service: document.querySelector("input[name=service]:checked").value,
  hours: Number($("hours").value),
  extras: [...document.querySelectorAll("#extras input:checked")].map(i => i.value),
});

async function price() {
  const turn = ++latest;
  $("hoursOut").textContent = $("hours").value;
  const result = await api("/api/estimate", choice());
  if (turn !== latest) return;
  $("lines").replaceChildren(...result.lines.map(([label, amount]) => el("li", {}, el("span", { textContent: label }), el("span", { textContent: money(amount) }))));
  $("total").textContent = money(result.total);
}

function setHours() {
  const s = catalogue.services[choice().service], h = $("hours");
  const value = Number(h.value) || s.min;
  Object.assign(h, { min: s.min, max: s.max });
  h.value = Math.min(s.max, Math.max(s.min, value));
}

function checkDay() {
  const taken = catalogue.booked.includes($("day").value);
  $("dayNote").textContent = taken ? "That date is already booked. Choose another." : "";
  $("send").disabled = taken;
}

async function start() {
  catalogue = await api("/api/catalogue");
  $("services").replaceChildren(...Object.entries(catalogue.services).map(([id, s], i) =>
    el("label", {}, el("input", { type: "radio", name: "service", value: id, checked: i === 0 }), el("span", { textContent: s.name }), el("small", { textContent: s.blurb }))));
  $("extras").replaceChildren(...Object.entries(catalogue.extras).map(([id, e]) =>
    el("label", {}, el("input", { type: "checkbox", value: id }), el("span", { textContent: e.name }), el("span", { textContent: money(e.price) }))));
  Object.assign($("day"), { min: catalogue.first, max: catalogue.last, value: catalogue.first });
  setHours(); checkDay(); await price();
}

$("services").addEventListener("change", () => { setHours(); price(); });
$("extras").addEventListener("change", price);
$("hours").addEventListener("input", price);
$("day").addEventListener("change", checkDay);
$("form").addEventListener("submit", async event => {
  event.preventDefault();
  $("error").textContent = "";
  $("send").disabled = true;
  try {
    const result = await api("/api/request", { ...choice(), day: $("day").value, name: $("name").value, email: $("email").value, notes: $("notes").value });
    $("reference").textContent = result.reference;
    $("quote").hidden = true; $("done").hidden = false;
    $("done").scrollIntoView({ block: "nearest" });
  } catch (error) { $("error").textContent = error.message; }
  $("send").disabled = false;
});
$("again").addEventListener("click", () => { $("form").reset(); $("done").hidden = true; $("quote").hidden = false; start(); });
start().catch(error => { $("error").textContent = error.message; });
