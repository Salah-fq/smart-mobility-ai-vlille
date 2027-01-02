"use strict";

const COLORS = { low: "#f3a576", ok: "#7d8794", high: "#84b4e8", closed: "#ffffff" };
const byId = (id) => document.getElementById(id);
const plural = (count, word) => `${count} ${word}${count > 1 ? "s" : ""}`;
const plain = (text) => text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

function stateOf(station) {
  if (!station.open) return "closed";
  if (station.bikes === 0) return "empty";
  if (station.docks === 0) return "full";
  if (station.bikes <= 2) return "low";
  if (station.docks <= 2) return "high";
  return "ok";
}

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

// Vélos sur 24 h. Un relevé manquant coupe la ligne ; un relevé isolé reste un point.
function sparkline(history) {
  const width = 230, height = 54, top = Math.max(1, ...history.filter((value) => value !== null));
  const x = (index) => 3 + (index * (width - 6)) / (history.length - 1);
  const y = (value) => height - 3 - (value * (height - 6)) / top;
  const space = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(space, "svg");
  const known = history.filter((value) => value !== null).length;
  svg.setAttribute("width", width);
  svg.setAttribute("height", height);
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `Vélos disponibles sur 24 heures, ${plural(known, "relevé")}, maximum ${top}`);
  const draw = (tag, attributes) => {
    const node = document.createElementNS(space, tag);
    for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
    svg.append(node);
  };
  draw("path", { d: `M0 ${height - 2}H${width}`, stroke: "#d9dee5" });
  let run = [];
  for (let index = 0; index <= history.length; index += 1) {
    const value = history[index];
    if (value !== null && value !== undefined) {
      run.push([x(index), y(value)]);
    } else if (run.length) {
      if (run.length === 1) draw("circle", { cx: run[0][0], cy: run[0][1], r: 2.5, fill: "#17202b" });
      else draw("path", { d: `M${run.map((point) => point.join(" ")).join("L")}`, fill: "none", stroke: "#17202b", "stroke-width": 2 });
      run = [];
    }
  }
  return svg;
}

function popup(station) {
  const box = element("div");
  const known = station.history.filter((value) => value !== null).length;
  box.append(element("h3", station.name));
  const counts = `${plural(station.bikes, "vélo")}, ${plural(station.docks, "place")}`;
  box.append(element("p", station.open ? counts : "Station fermée au dernier relevé"));
  if (known) {
    box.append(sparkline(station.history));
    box.append(element("p", `Vélos sur 24 h (${plural(known, "relevé")})`, "muted"));
  }
  return box;
}

function marker(station) {
  const state = stateOf(station);
  const options = { title: station.name, alt: station.name };
  if (state === "empty" || state === "full") {
    const icon = L.divIcon({ className: `key marker ${state}`, html: state === "empty" ? "V" : "P", iconSize: [24, 24] });
    return L.marker([station.lat, station.lon], { ...options, icon, zIndexOffset: 1000 });
  }
  return L.circleMarker([station.lat, station.lon], {
    radius: state === "ok" ? 6 : 8,
    color: "#17202b",
    weight: 1,
    dashArray: state === "closed" ? "3 2" : null,
    fillColor: COLORS[state],
    fillOpacity: 0.95,
  });
}

function showTime(data) {
  const taken = new Date(data.collected_at_utc);
  const age = Math.max(0, Math.round((Date.now() - taken) / 60000));
  const time = taken.toLocaleString("fr-FR", { timeZone: "Europe/Paris", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });
  const old = age >= 60 ? `il y a ${Math.floor(age / 60)} h ${String(age % 60).padStart(2, "0")}` : `il y a ${age} min`;
  byId("when").textContent = `Relevé du ${time}, ${old}`;
}

function start(data) {
  const map = L.map("map", { zoomControl: false }).setView([50.64, 3.07], 13);
  L.control.zoom({ position: "topright" }).addTo(map);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> | Données Ilévia, MEL',
  }).addTo(map);

  const stations = data.stations.map((station) => {
    const layer = marker(station).bindPopup(() => popup(station), { minWidth: 240 });
    return { ...station, state: stateOf(station), layer, key: plain(station.name) };
  });
  const count = (state) => stations.filter((station) => station.state === state).length;
  byId("n-all").textContent = stations.length;
  byId("n-empty").textContent = count("empty");
  byId("n-full").textContent = count("full");

  let filter = "all";
  function refresh() {
    const query = plain(byId("search").value.trim());
    const shown = stations.filter((station) => (filter === "all" || station.state === filter) && station.key.includes(query));
    for (const station of stations) {
      if (shown.includes(station)) station.layer.addTo(map);
      else station.layer.remove();
    }
    shown.sort((one, two) => one.name.localeCompare(two.name, "fr"));
    const rows = shown.map((station) => {
      const row = element("li");
      const button = element("button");
      button.type = "button";
      button.append(element("span", station.name));
      const counts = `${plural(station.bikes, "vélo")} · ${plural(station.docks, "place")}`;
      button.append(element("span", station.open ? counts : "fermée", "count"));
      button.addEventListener("click", () => {
        map.setView([station.lat, station.lon], 16);
        station.layer.openPopup();
      });
      row.append(button);
      return row;
    });
    byId("list").replaceChildren(...(rows.length ? rows : [element("li", "Aucune station ne correspond.", "none")]));
  }
  for (const button of document.querySelectorAll("[data-filter]")) {
    button.addEventListener("click", () => {
      filter = button.dataset.filter;
      for (const other of document.querySelectorAll("[data-filter]")) other.setAttribute("aria-pressed", String(other === button));
      refresh();
    });
  }
  byId("search").addEventListener("input", refresh);
  refresh();

  const collection = data.collection;
  const days = collection.usable_days.toLocaleString("fr-FR", { maximumFractionDigits: 1 });
  byId("needed").textContent = collection.needed_days;
  byId("progress").max = collection.needed_days;
  byId("progress").value = collection.usable_days;
  byId("collection").textContent = `Jours utilisables : ${days} sur ${collection.needed_days}. Relevés reçus : ${collection.received} sur ${collection.expected} attendus.`;
  showTime(data);
  setInterval(() => showTime(data), 60000);
}

fetch("data/live.json", { cache: "no-store" })
  .then((response) => {
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  })
  .then(start)
  .catch((error) => {
    console.error(error);
    byId("when").textContent = "Les relevés n'ont pas pu être chargés. Réessayez dans quelques minutes.";
  });
