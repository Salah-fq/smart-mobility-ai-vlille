"use strict";

// Lit les relevés publics de la branche « live-data » : aucun serveur à maintenir.
const SNAPSHOTS_URL = "https://raw.githubusercontent.com/Salah-fq/smart-mobility-ai-vlille/live-data/status/";
const SLOT = 10 * 60 * 1000;
const SLOTS_PER_DAY = 144;

/** Ligne : « instant,station:vélos:places:ouverte station:… ». Une ligne coupée est ignorée. */
function parseSnapshot(line) {
  const comma = line.indexOf(",");
  const takenAt = Date.parse(line.slice(0, comma));
  if (comma < 0 || Number.isNaN(takenAt)) return null;
  const states = new Map();
  for (const cell of line.slice(comma + 1).trim().split(" ")) {
    const parts = cell.split(":");
    const [bikes, docks] = [Number(parts[1]), Number(parts[2])];
    if (parts.length !== 4 || !Number.isInteger(bikes) || !Number.isInteger(docks)) return null;
    states.set(parts[0], { bikes, docks, open: parts[3] === "1" });
  }
  return { takenAt, slot: Math.round(takenAt / SLOT), states };
}

/** Dernier état de chaque station et ses vélos sur 24 h ; un relevé manquant reste vide. */
function buildView(texts, stations) {
  const slots = new Map();
  for (const line of texts.join("\n").split("\n")) {
    const snapshot = line.trim() ? parseSnapshot(line) : null;
    if (snapshot && !slots.has(snapshot.slot)) slots.set(snapshot.slot, snapshot);
  }
  if (!slots.size) throw new Error("Aucun relevé lisible");
  const last = slots.get(Math.max(...slots.keys()));
  const day = Array.from({ length: SLOTS_PER_DAY + 1 }, (_, index) => slots.get(last.slot - SLOTS_PER_DAY + index));
  return {
    takenAt: last.takenAt,
    received: day.slice(1).filter(Boolean).length,
    stations: stations.filter((station) => last.states.has(station.id)).map((station) => ({
      ...station,
      ...last.states.get(station.id),
      history: day.map((snapshot) => {
        const state = snapshot && snapshot.states.get(station.id);
        return state && state.open ? state.bikes : null;
      }),
    })),
  };
}

async function loadSnapshots() {
  const days = [1, 0].map((back) => new Date(Date.now() - back * 86400000).toISOString().slice(0, 10));
  const texts = await Promise.all(days.map(async (day) => {
    const response = await fetch(`${SNAPSHOTS_URL}${day}.csv`);
    if (response.status === 404) return ""; // Juste après minuit, le fichier du jour n'existe pas.
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.text();
  }));
  return texts;
}
