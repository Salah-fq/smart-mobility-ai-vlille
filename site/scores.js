"use strict";

// Affiche site/scores.json, calculé par scripts/score_live.py : aucun score n'est calculé ici.
const TARGETS = {
  empty: { title: "Station vide dans une heure", useful: "Pas encore vides", became: "s'est vidée", state: "vide" },
  full: { title: "Station pleine dans une heure", useful: "Pas encore pleines", became: "s'est remplie", state: "pleine" },
};
const METHODS = { no_change: "Rien ne change", past_rate: "Fréquence passée" };
const MIN_SLOTS = 72; // Une demi-journée : en dessous, un point du graphique serait trompeur.
const byId = (id) => document.getElementById(id);
const number = (value, digits = 0) => value.toLocaleString("fr-FR", { minimumFractionDigits: digits, maximumFractionDigits: digits });
const perThousand = (value) => number(value * 1000, 1);
const dayName = (day, month = "long") => new Date(`${day}T12:00:00Z`).toLocaleDateString("fr-FR", { timeZone: "UTC", day: "numeric", month });

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function shape(tag, attributes, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  if (text !== undefined) node.textContent = text;
  return node;
}

function methodCell(key, name) {
  const cell = element("th");
  cell.scope = "row";
  cell.append(element("i", undefined, `swatch ${key}`), name);
  return cell;
}

function scoreCell(value, gain) {
  const cell = element("td");
  if (value === null) {
    cell.append(element("span", "–", "muted"));
    return cell;
  }
  cell.append(element("b", perThousand(value)));
  if (gain) {
    const percent = (part) => number(Math.abs(part) * 100);
    cell.append(element("small", `${percent(gain.value)} % d'erreur en ${gain.value >= 0 ? "moins" : "plus"}`));
    if (gain.low !== null) {
      const signed = (part) => `${part >= 0 ? "−" : "+"}${percent(part)}`;
      cell.append(element("small", `entre ${signed(gain.low)} et ${signed(gain.high)} %`));
    }
  }
  return cell;
}

function scoreTable(scores, target) {
  const table = element("table");
  const head = element("tr");
  for (const label of ["Erreur pour 1 000 prévisions", "Toutes les stations", TARGETS[target].useful]) {
    const cell = element("th", label);
    cell.scope = "col";
    head.append(cell);
  }
  table.append(element("thead"), element("tbody"));
  table.tHead.append(head);
  for (const [key, name] of Object.entries(METHODS)) {
    const row = element("tr");
    row.append(methodCell(key, name));
    if (scores.all[key] === null) {
      const cell = element("td", "après un premier jour complet", "muted");
      cell.colSpan = 2;
      row.append(cell);
    } else {
      for (const scope of ["all", "useful"]) row.append(scoreCell(scores[scope][key], key === "past_rate" ? scores[scope].reduction : null));
    }
    table.tBodies[0].append(row);
  }
  const model = element("tr");
  const waiting = element("td", "pas encore entraîné", "muted");
  waiting.colSpan = 2;
  model.append(methodCell("model", "Modèle"), waiting);
  table.tBodies[0].append(model);
  return table;
}

/** Erreur de chaque jour ; un jour trop incomplet coupe la ligne. */
function dailyChart(days, target) {
  const width = 480, height = 190, left = 34, right = 10, top = 10, bottom = 24;
  const first = Date.parse(days[0].day);
  const points = days.filter((day) => day.slots >= MIN_SLOTS).map((day) => {
    const scores = day[target].all;
    return { day: day.day, slots: day.slots, index: (Date.parse(day.day) - first) / 86400000, values: Object.keys(METHODS).map((key) => (scores[key] === null ? null : (scores[key] / scores.n) * 1000)) };
  });
  if (points.length < 2) return null;
  const last = points.at(-1).index, start = points[0].index;
  const highest = Math.max(...points.flatMap((point) => point.values.filter((value) => value !== null)));
  const step = [0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500].find((size) => highest / size <= 4) || 1000;
  const ceiling = Math.max(step, Math.ceil(highest / step) * step);
  const x = (index) => left + ((index - start) * (width - left - right)) / (last - start);
  const y = (value) => top + (1 - value / ceiling) * (height - top - bottom);
  const box = element("div", undefined, "chart");
  const svg = shape("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": `Erreur par jour, station ${TARGETS[target].state}. Les valeurs sont dans le tableau jour par jour.` });
  for (let value = 0; value <= ceiling + step / 2; value += step) {
    svg.append(shape("path", { class: "grid", d: `M${left} ${y(value)}H${width - right}` }));
    svg.append(shape("text", { x: left - 6, y: y(value) + 4, "text-anchor": "end" }, number(value, step < 1 ? 1 : 0)));
  }
  svg.append(shape("text", { x: left, y: height - 4 }, dayName(points[0].day, "short")));
  svg.append(shape("text", { x: width - right, y: height - 4, "text-anchor": "end" }, dayName(points.at(-1).day, "short")));
  Object.keys(METHODS).forEach((key, method) => {
    let path = "", previous = null;
    points.forEach((point, position) => {
      const value = point.values[method];
      if (value === null) return;
      const joined = previous !== null && point.index - previous === 1;
      const next = points[position + 1];
      const followed = next && next.values[method] !== null && next.index - point.index === 1;
      path += `${joined ? "L" : "M"}${x(point.index)} ${y(value)}`;
      if (!joined && !followed) svg.append(shape("circle", { class: key, cx: x(point.index), cy: y(value), r: 4 }));
      previous = point.index;
    });
    if (path) svg.append(shape("path", { class: `line ${key}`, d: path }));
  });
  const cross = shape("path", { class: "cross", d: "" });
  svg.append(cross);
  const tip = element("div", undefined, "tip");
  tip.hidden = true;
  svg.addEventListener("pointermove", (event) => {
    const area = svg.getBoundingClientRect();
    const at = ((event.clientX - area.left) / area.width) * width;
    const point = points.reduce((best, other) => (Math.abs(x(other.index) - at) < Math.abs(x(best.index) - at) ? other : best));
    cross.setAttribute("d", `M${x(point.index)} ${top}V${height - bottom}`);
    tip.replaceChildren(element("p", `${dayName(point.day)}, ${point.slots} créneaux sur 144`, "muted"));
    Object.entries(METHODS).forEach(([key, name], method) => {
      if (point.values[method] === null) return;
      const line = element("p");
      line.append(element("i", undefined, `swatch ${key}`), `${name} : ${number(point.values[method], 1)}`);
      tip.append(line);
    });
    tip.hidden = false;
    const ratio = (x(point.index) / width) * area.width;
    const room = ratio + 12 + tip.offsetWidth <= area.width;
    tip.style.left = `${room ? ratio + 12 : Math.max(0, ratio - 12 - tip.offsetWidth)}px`;
  });
  svg.addEventListener("pointerleave", () => {
    tip.hidden = true;
    cross.setAttribute("d", "");
  });
  box.append(svg, tip);
  return box;
}

function targetSection(board, target) {
  const scores = board.summary[target], words = TARGETS[target];
  const section = element("section", undefined, "target");
  section.append(element("h2", words.title), scoreTable(scores, target));
  const { n, events } = scores.useful;
  section.append(element("p", n ? `Dans ${number(events)} cas sur ${number(n)}, une station pas encore ${words.state} ${words.became} une heure plus tard. « Rien ne change » les manque tous.` : "", "muted"));
  const chart = dailyChart(board.days, target);
  if (chart) section.append(element("h3", "Erreur pour 1 000 prévisions, par jour"), chart);
  return section;
}

function dayTable(days) {
  const table = byId("days");
  const head = element("tr");
  const labels = ["Jour (UTC)", "Créneaux sur 144", "Vide : rien ne change", "Vide : fréquence passée", "Pleine : rien ne change", "Pleine : fréquence passée"];
  for (const label of labels) {
    const cell = element("th", label);
    cell.scope = "col";
    head.append(cell);
  }
  const top = element("thead"), body = element("tbody");
  top.append(head);
  for (const day of [...days].reverse()) {
    const row = element("tr");
    const name = element("th", dayName(day.day));
    name.scope = "row";
    row.append(name, element("td", number(day.slots)));
    for (const target of Object.keys(TARGETS)) {
      const scores = day[target].all;
      for (const key of Object.keys(METHODS)) row.append(element("td", scores[key] === null ? "–" : perThousand(scores[key] / scores.n)));
    }
    body.append(row);
  }
  table.replaceChildren(top, body);
}

function show(board) {
  const ready = board.usable_days >= board.needed_days;
  byId("progress-title").textContent = ready ? "Assez de relevés pour entraîner le modèle" : "Trop tôt pour conclure";
  byId("bar").style.width = `${Math.min(100, (board.usable_days / board.needed_days) * 100)}%`;
  byId("progress-text").textContent = `${number(board.usable_days, board.usable_days < 10 ? 2 : 1)} jour${board.usable_days >= 2 ? "s" : ""} de relevés utilisables sur ${board.needed_days}. Relevés reçus : ${number(board.received)} sur ${number(board.expected)} attendus.`;
  const summary = board.summary;
  if (summary) {
    const range = summary.days === 1 ? `le ${dayName(summary.from)}` : `du ${dayName(summary.from)} au ${dayName(summary.to)}`;
    byId("period").textContent = `${number(summary.empty.all.n)} prévisions notées ${range}. Les méthodes affichées sont comparées sur les mêmes prévisions.`;
    byId("targets").replaceChildren(...Object.keys(TARGETS).map((target) => targetSection(board, target)));
    dayTable(board.days);
  } else {
    byId("period").textContent = "Aucune prévision notée : il faut deux relevés séparés d'une heure.";
    document.querySelector("details").hidden = true;
  }
  const time = new Date(board.last_snapshot_utc).toLocaleString("fr-FR", { timeZone: "Europe/Paris", day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit" });
  byId("updated").textContent = `Calculé avec les relevés reçus jusqu'au ${time}, heure de Lille. Données Ilévia, MEL.`;
  byId("message").hidden = true;
  byId("board").hidden = false;
}

fetch("scores.json", { cache: "no-cache" })
  .then((response) => {
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  })
  .then(show)
  .catch((error) => {
    console.error(error);
    byId("message").textContent = "Les scores n'ont pas pu être chargés. Réessayez dans quelques minutes.";
  });
