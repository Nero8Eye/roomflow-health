// Tests of the pure helpers of the editor panel and a render smoke test with a minimal fake DOM.
import assert from "node:assert/strict";
import test from "node:test";

class FakeNode {
  constructor(tag) {
    this.tag = tag;
    this.children = [];
    this.dataset = {};
    this.style = { setProperty() {} };
    this.listeners = {};
    this.className = "";
    this.textContent = "";
  }
  get nodeType() {
    return 1;
  }
  append(...nodes) {
    this.children.push(...nodes);
  }
  replaceChildren(...nodes) {
    this.children = nodes;
  }
  addEventListener(name, fn) {
    this.listeners[name] = fn;
  }
  setAttribute(name, value) {
    if (name.startsWith("data-")) this.dataset[name.slice(5)] = value;
  }
  toggleAttribute() {}
  attachShadow() {
    this.shadow = new FakeNode("#shadow");
    return this.shadow;
  }
  querySelectorAll() {
    return [];
  }
}

globalThis.document = { createElement: (tag) => new FakeNode(tag), createTextNode: (text) => ({ nodeType: 3, text }) };
globalThis.window = { addEventListener() {}, removeEventListener() {}, confirm: () => true };
globalThis.HTMLElement = FakeNode;
const registry = {};
globalThis.customElements = { get: (name) => registry[name], define: (name, cls) => (registry[name] = cls) };

const panel = await import("../../custom_components/roomflow_health/frontend/roomflow-health-panel.js");

const limits = (a, b, c, d) => ({ low_crit: a, low_warn: b, high_warn: c, high_crit: d });
const metrics = ["temperature", "co2"];
const defaults = {
  bedroom: { temperature: limits(14, 16, 20, 25), co2: limits(null, null, 1000, 1500) },
  other: { temperature: limits(10, 16, 26, 30), co2: limits(null, null, 1000, 1500) },
};
const fresh = () => ({ types: {}, rooms: {} });

test("changing a built-in limit stores an override and resetting removes it", () => {
  const cfg = fresh();
  panel.setLimit(cfg, defaults, "bedroom", "co2", "high_warn", 800);
  assert.equal(cfg.types.bedroom.limits.co2.high_warn, 800);
  assert.equal(cfg.types.bedroom.limits.co2.high_crit, 1500);
  panel.setLimit(cfg, defaults, "bedroom", "co2", "high_warn", 1000);
  assert.deepEqual(cfg.types, {});
  panel.setLimit(cfg, defaults, "bedroom", "co2", "high_warn", 900);
  panel.resetLimits(cfg, defaults, "bedroom", "co2");
  assert.deepEqual(cfg.types, {});
});

test("custom types copy limits, get unique ids and reassign rooms on delete", () => {
  const cfg = fresh();
  const id = panel.createType(cfg, defaults, metrics, "Gäste Zimmer!", "bedroom");
  assert.equal(id, "custom_gaste_zimmer");
  assert.deepEqual(cfg.types[id].limits.temperature, limits(14, 16, 20, 25));
  assert.equal(panel.createType(cfg, defaults, metrics, "Gäste Zimmer!", "other"), "custom_gaste_zimmer_2");
  cfg.rooms.a = { type: id };
  assert.equal(panel.roomsUsingType(cfg, id), 1);
  panel.deleteType(cfg, id);
  assert.equal(cfg.rooms.a.type, "other");
  assert.equal(cfg.types[id], undefined);
});

test("limit order check ignores empty limits", () => {
  assert.ok(panel.limitsOrdered(limits(null, null, 1000, 1500)));
  assert.ok(!panel.limitsOrdered(limits(14, 16, 12, 25)));
  const cfg = fresh();
  panel.setLimit(cfg, defaults, "bedroom", "temperature", "high_warn", 10);
  const problems = panel.checkConfig(cfg, defaults, metrics);
  assert.deepEqual(problems.map((p) => p.code), ["limitOrder"]);
});

test("room helpers: suggestions, auto assign and duplicate detection", () => {
  const disc = {
    areas: {
      a: { suggest: { type: "bedroom", sensors: { co2: "sensor.c", temperature: "sensor.t" }, speakers: ["media_player.x"] } },
      b: { suggest: { type: "other", sensors: { co2: "sensor.d" }, speakers: [] } },
    },
  };
  const cfg = fresh();
  assert.deepEqual(panel.suggestedAreas(cfg, disc), ["a"]);
  const room = panel.newRoom(disc.areas.a.suggest);
  room.sensors.co2 = "sensor.mine";
  panel.autoAssign(room, disc.areas.a.suggest, false);
  assert.deepEqual(room.sensors, { co2: "sensor.mine", temperature: "sensor.t" });
  panel.autoAssign(room, disc.areas.a.suggest, true);
  assert.equal(room.sensors.co2, "sensor.c");
  cfg.rooms.a = room;
  room.sensors.temperature = "sensor.c";
  assert.ok(panel.checkConfig(cfg, defaults, metrics).some((p) => p.code === "duplicateSensor"));
  assert.deepEqual(panel.suggestedAreas(cfg, disc), []);
});

test("translator falls back to English and fills variables", () => {
  assert.equal(panel.translator("de")("tabRooms"), "Räume");
  assert.equal(panel.translator("fr")("tabRooms"), "Rooms");
  assert.match(panel.translator("en")("usedBy", { n: 3 }), /3/);
});

test("panel renders all tabs from a state without throwing", async () => {
  const state = {
    config: {
      version: 1,
      apartment_name: "Home",
      stale_minutes: 120,
      types: {},
      rooms: { a: { enabled: true, type: "bedroom", in_apartment: true, alerts: true, speakers: [], sensors: { co2: "sensor.c" } } },
      alerts: {
        notify_services: [], speakers: [], tts_entity: "", sound_media: "", volume: 0, scripts: [], recovery: true, clear_minutes: 2,
        levels: { warning: { channels: ["notify"], delay: 10, repeat: 120 }, critical: { channels: ["notify"], delay: 2, repeat: 15 }, sensor: { channels: [], delay: 30, repeat: 0 } },
        quiet: { enabled: true, start: "22:00", end: "07:00", speaker: false, warnings: false },
      },
    },
    discovery: {
      floors: [{ id: "f", name: "OG", level: 1 }],
      areas: { a: { name: "Schlafzimmer", floor_id: "f", suggest: { type: "bedroom", sensors: { co2: "sensor.c" }, speakers: [] } } },
      sensors: [{ entity_id: "sensor.c", name: "CO2", unit: "ppm", metric: "co2", area_id: "a" }],
      media_players: [], tts: [], scripts: [], notify_services: ["notify.phone"],
    },
    status: { rooms: [], apartment: {}, alerts: {} },
    defaults: { ...defaults, bedroom: defaults.bedroom },
    metrics,
    units: { temperature: "°C", co2: "ppm" },
    room_types: ["bedroom", "other"],
  };
  const el = new (registry["roomflow-health-panel"])();
  el._hass = { language: "de", callWS: async () => state };
  el._t = panel.translator("de");
  el._data = state;
  el._cfg = JSON.parse(JSON.stringify(state.config));
  el._baseline = JSON.stringify(el._cfg);
  const texts = (node) => (node.nodeType === 3 ? [node.text] : (node.children || []).flatMap(texts));
  for (const tab of ["rooms", "types", "alerts"]) {
    el._tab = tab;
    el._open.add("a");
    el._render();
    assert.ok(!texts(el._root).some((text) => text.includes("[object")), `stray object text in tab ${tab}`);
    assert.ok(texts(el._root).includes("Schlafzimmer") || tab !== "rooms");
  }
  assert.equal(el._dirty(), false);
  el._cfg.apartment_name = "X";
  assert.equal(el._dirty(), true);
});
