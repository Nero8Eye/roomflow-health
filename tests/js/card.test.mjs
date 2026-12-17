// Smoke test of the dashboard card with a minimal fake DOM.
import assert from "node:assert/strict";
import { test } from "node:test";

class FakeElement {
  attachShadow() {
    this.shadow = { innerHTML: "", addEventListener: (name, handler) => (this.clickHandler = handler) };
    return this.shadow;
  }
  get isConnected() {
    return true;
  }
  dispatchEvent(event) {
    this.lastEvent = event;
  }
}
class FakeEvent {
  constructor(type, init) {
    this.type = type;
    this.detail = init && init.detail;
  }
}
globalThis.HTMLElement = FakeElement;
globalThis.CustomEvent = FakeEvent;
const registry = new Map();
globalThis.customElements = { get: (name) => registry.get(name), define: (name, cls) => registry.set(name, cls) };
globalThis.window = globalThis;
globalThis.document = { createElement: () => ({ addEventListener() {} }) };

await import("../../custom_components/roomflow_health/frontend/roomflow-health-card.js");

const limits = { low_crit: null, low_warn: null, high_warn: 1000, high_crit: 2000 };

function metric(value, level, extra = {}) {
  return { entity_id: "sensor.co2", unit: "ppm", limits, value, level, direction: level === "ok" ? null : "high", score: 50, sensor: "ok", ...extra };
}

const status = {
  apartment: { name: "Wohnung", health: "critical", score: 55, rooms: 1, warnings: 0, criticals: 1, sensor_issues: 1 },
  rooms: [
    {
      id: "r1", name: "Schlafzimmer <b>", type: "bedroom", floor: "OG", in_apartment: true, health: "critical", score: 40,
      metrics: { co2: metric(2150, "critical"), humidity: metric(null, "unknown", { entity_id: "sensor.hum", unit: "%", sensor: "offline" }) },
      issues: [{ metric: "co2", level: "critical", direction: "high", value: 2150 }],
      sensor_issues: [{ metric: "humidity", reason: "offline", entity_id: "sensor.hum" }],
    },
    { id: "r2", name: "Keller", type: "basement", floor: null, in_apartment: false, health: "ok", score: 100, metrics: { co2: metric(600, "ok") }, issues: [], sensor_issues: [] },
  ],
  alerts: { enabled: true, quiet: false, snoozed: {}, episodes: [{ notified: true, acknowledged: false }] },
};

function makeCard() {
  const Card = registry.get("roomflow-health-card");
  const card = new Card();
  card.setConfig({});
  const calls = [];
  let push;
  card.hass = {
    language: "de",
    callService: (...args) => calls.push(args),
    connection: { subscribeMessage: async (callback) => ((push = callback), () => {}) },
  };
  return { card, calls, push: async (data) => { await Promise.resolve(); push(data); } };
}

test("card is registered with the card picker", () => {
  assert.ok(registry.get("roomflow-health-card"));
  assert.ok(registry.get("roomflow-health-card-editor"));
  assert.equal(window.customCards[0].type, "roomflow-health-card");
});

test("renders apartment, problems and escapes room names", async () => {
  const { card, push } = makeCard();
  await push(status);
  const html = card.shadow.innerHTML;
  assert.match(html, /1 kritisch/);
  assert.match(html, /1 Sensorproblem/);
  assert.match(html, /Schlafzimmer &lt;b&gt;/);
  assert.doesNotMatch(html, /Schlafzimmer <b>/);
  assert.match(html, /Sensor nicht erreichbar/);
  assert.match(html, /Ausserhalb der Wohnung/);
  assert.match(html, /2\.150 ppm/);
});

test("compact mode hides values until a room is expanded", async () => {
  const { card, push } = makeCard();
  card.setConfig({ compact: true });
  await push(status);
  assert.doesNotMatch(card.shadow.innerHTML, /class="chips"/);
  card._onClick({ target: { closest: () => ({ dataset: { action: "toggle", id: "r1" } }) } });
  assert.match(card.shadow.innerHTML, /class="chips"/);
  assert.match(card.shadow.innerHTML, /class="details"/);
});

test("collapsed mode shows only the summary until the header is tapped", async () => {
  const { card, push } = makeCard();
  card.setConfig({ collapsed: true, compact: true });
  await push(status);
  const closed = card.shadow.innerHTML;
  assert.match(closed, /1 kritisch/);
  assert.match(closed, /data-action="toggle-card"/);
  assert.doesNotMatch(closed, /class="tile"/);
  assert.doesNotMatch(closed, /class="note"/);
  card._onClick({ target: { closest: () => ({ dataset: { action: "toggle-card" } }) } });
  const open = card.shadow.innerHTML;
  assert.match(open, /class="tile"/);
  assert.match(open, /class="note"/);
  assert.match(open, /class="dense"|dense/);
  card._onClick({ target: { closest: () => ({ dataset: { action: "toggle-card" } }) } });
  assert.doesNotMatch(card.shadow.innerHTML, /class="tile"/);
});

test("buttons call the services", async () => {
  const { card, calls, push } = makeCard();
  await push(status);
  assert.match(card.shadow.innerHTML, /data-action="acknowledge"/);
  card._onClick({ target: { closest: () => ({ dataset: { action: "snooze" } }) } });
  card._onClick({ target: { closest: () => ({ dataset: { action: "acknowledge" } }) } });
  assert.deepEqual(calls[0], ["roomflow_health", "snooze", { minutes: 60 }]);
  assert.deepEqual(calls[1], ["roomflow_health", "acknowledge", {}]);
});

test("more-info event carries the entity id", async () => {
  const { card, push } = makeCard();
  await push(status);
  card._onClick({ target: { closest: () => ({ dataset: { action: "more-info", entity: "sensor.co2" } }) } });
  assert.equal(card.lastEvent.type, "hass-more-info");
  assert.equal(card.lastEvent.detail.entityId, "sensor.co2");
});

test("shows snooze state, empty and error states", async () => {
  const { card, push } = makeCard();
  await push({ ...status, alerts: { enabled: true, quiet: false, snoozed: { "*": 4102444800 }, episodes: [] } });
  assert.match(card.shadow.innerHTML, /Stumm bis/);
  assert.match(card.shadow.innerHTML, /data-action="clear"/);
  await push({ apartment: {}, rooms: [], alerts: {} });
  assert.match(card.shadow.innerHTML, /Noch keine Räume/);
  card._error = "notLoaded";
  card._render();
  assert.match(card.shadow.innerHTML, /nicht geladen/);
});
