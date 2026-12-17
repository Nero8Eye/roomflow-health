/* RoomFlow Health editor panel: rooms, room types with their limits, and alerts. */

const clone = (value) => JSON.parse(JSON.stringify(value));
const LIMIT_KEYS = ["low_crit", "low_warn", "high_warn", "high_crit"];
const LEVELS = ["warning", "critical", "sensor"];
const CHANNELS = ["notify", "speaker", "persistent", "script"];
const POLL_MS = 10000;
const MAX_NAME = 40;

/* ------------------------------------------------------------------ pure helpers (unit tested) */

export function isCustomType(typeId) {
  return typeof typeId === "string" && typeId.startsWith("custom_");
}

/** Limits that apply to a metric of a room type: the user's override, else the built-in set. */
export function effectiveLimits(cfg, defaults, typeId, metric) {
  const override = cfg.types && cfg.types[typeId] && cfg.types[typeId].limits && cfg.types[typeId].limits[metric];
  if (override) return { ...override };
  return { ...((defaults[typeId] || defaults.other)[metric]) };
}

export function limitsOrdered(limits) {
  const chain = LIMIT_KEYS.map((key) => limits[key]).filter((value) => value !== null && value !== undefined);
  return chain.every((value, index) => index === 0 || chain[index - 1] <= value);
}

function sameLimits(a, b) {
  return LIMIT_KEYS.every((key) => (a[key] ?? null) === (b[key] ?? null));
}

/** Remove built-in overrides that equal the defaults, so only real changes are stored. */
export function pruneType(cfg, defaults, typeId) {
  const spec = cfg.types[typeId];
  if (!spec || isCustomType(typeId)) return;
  for (const [metric, limits] of Object.entries(spec.limits)) {
    if (sameLimits(limits, defaults[typeId][metric])) delete spec.limits[metric];
  }
  if (!Object.keys(spec.limits).length) delete cfg.types[typeId];
}

export function setLimit(cfg, defaults, typeId, metric, key, value) {
  const limits = { ...effectiveLimits(cfg, defaults, typeId, metric), [key]: value };
  cfg.types[typeId] = cfg.types[typeId] || { name: null, limits: {} };
  cfg.types[typeId].limits[metric] = limits;
  pruneType(cfg, defaults, typeId);
}

export function resetLimits(cfg, defaults, typeId, metric) {
  if (!cfg.types[typeId]) return;
  delete cfg.types[typeId].limits[metric];
  pruneType(cfg, defaults, typeId);
}

export function customTypeId(name, existing) {
  const slug = String(name).toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 24) || "type";
  let id = `custom_${slug}`;
  for (let n = 2; existing.includes(id); n += 1) id = `custom_${slug}_${n}`;
  return id;
}

/** Create a custom room type with a full copy of the limits of another type; returns its id. */
export function createType(cfg, defaults, metrics, name, baseId) {
  const id = customTypeId(name, Object.keys(cfg.types));
  const limits = {};
  for (const metric of metrics) limits[metric] = effectiveLimits(cfg, defaults, baseId, metric);
  cfg.types[id] = { name: String(name).trim().slice(0, MAX_NAME), limits };
  return id;
}

export function deleteType(cfg, typeId) {
  delete cfg.types[typeId];
  for (const room of Object.values(cfg.rooms)) if (room.type === typeId) room.type = "other";
}

export function roomsUsingType(cfg, typeId) {
  return Object.values(cfg.rooms).filter((room) => room.type === typeId).length;
}

export function newRoom(suggest) {
  return {
    enabled: true,
    type: suggest.type || "other",
    in_apartment: true,
    alerts: true,
    speakers: [...(suggest.speakers || [])],
    sensors: { ...(suggest.sensors || {}) },
  };
}

/** Assign the suggested sensors; without `overwrite` only empty slots are filled. */
export function autoAssign(room, suggest, overwrite) {
  for (const [metric, entityId] of Object.entries(suggest.sensors || {})) {
    if (overwrite || !room.sensors[metric]) room.sensors[metric] = entityId;
  }
}

/** Areas that are not configured yet but have at least two recognisable sensors. */
export function suggestedAreas(cfg, disc) {
  return Object.entries(disc.areas)
    .filter(([id, area]) => !cfg.rooms[id] && Object.keys(area.suggest.sensors).length >= 2)
    .map(([id]) => id);
}

/** Problems that would make the backend refuse the configuration, or hints worth showing. */
export function checkConfig(cfg, defaults, metrics) {
  const problems = [];
  const typeIds = [...Object.keys(defaults), ...Object.keys(cfg.types).filter(isCustomType)];
  for (const typeId of new Set(typeIds)) {
    for (const metric of metrics) {
      if (!limitsOrdered(effectiveLimits(cfg, defaults, typeId, metric))) problems.push({ code: "limitOrder", typeId, metric });
    }
  }
  for (const [areaId, room] of Object.entries(cfg.rooms)) {
    const used = Object.values(room.sensors).filter(Boolean);
    if (new Set(used).size !== used.length) problems.push({ code: "duplicateSensor", areaId });
    if (room.enabled && !used.length) problems.push({ code: "noSensor", areaId, hint: true });
  }
  return problems;
}

/* ------------------------------------------------------------------ texts */

const STRINGS = {
  de: {
    title: "RoomFlow Health",
    tabRooms: "Räume",
    tabTypes: "Raumtypen",
    tabAlerts: "Allgemein & Alarme",
    save: "Speichern",
    saved: "Gespeichert",
    saving: "Speichere …",
    unsaved: "Ungespeicherte Änderungen",
    loadError: "Konnte nicht geladen werden",
    notLoaded: "RoomFlow Health ist nicht geladen.",
    roomsIntro: "Aktiviere die Bereiche, die als Raum überwacht werden sollen. Sensoren und Raumtyp werden vorgeschlagen und lassen sich ändern. Räume ohne Häkchen werden vorbereitet, aber nicht ausgewertet.",
    suggestRooms: "Räume mit erkannten Sensoren aktivieren ({n})",
    noSuggestions: "Keine weiteren Räume mit erkannten Sensoren.",
    noFloor: "Ohne Etage",
    sensorsFound: "{n} Sensoren erkannt",
    roomType: "Raumtyp",
    inApartment: "Gehört zur Wohnung",
    roomAlerts: "Alarme für diesen Raum",
    sensors: "Sensoren",
    none: "– nicht zugeordnet –",
    inThisRoom: "In diesem Raum",
    matching: "Passende Sensoren anderer Räume",
    others: "Alle weiteren Sensoren",
    autoAssign: "Automatisch zuordnen",
    autoAssignAll: "Neu erkennen (überschreibt)",
    speakers: "Lautsprecher dieses Raums",
    speakersHint: "Für gesprochene Alarme; ohne Auswahl gelten die Standard-Lautsprecher.",
    otherSpeakers: "Weitere Lautsprecher",
    status_ok: "Gut",
    status_warning: "Warnung",
    status_critical: "Kritisch",
    status_unknown: "Keine Daten",
    sensorProblem: "Sensorproblem",
    notAvailable: "nicht verfügbar",
    typesIntro: "Für jeden Raumtyp gelten vier Grenzen pro Wert: Unter «kritisch unter» ist ein Wert kritisch, zwischen «kritisch unter» und «Warnung unter» eine Warnung, bis «Warnung über» ist alles gut, darüber folgt Warnung und ab «kritisch über» kritisch. Leere Felder werden nicht verwendet.",
    typeSelect: "Raumtyp",
    typeBuiltin: "Mitgelieferter Typ: Änderungen überschreiben die Standardwerte, «Standard» setzt sie zurück.",
    typeCustom: "Eigener Raumtyp",
    typeName: "Name",
    usedBy: "Verwendet in {n} Räumen",
    newType: "Neuer Raumtyp",
    newTypeName: "Name des neuen Typs",
    basedOn: "Grenzwerte kopieren von",
    createType: "Anlegen",
    deleteType: "Typ löschen",
    deleteConfirm: "Raumtyp «{name}» löschen? Räume mit diesem Typ werden auf «Sonstiger Raum» gesetzt.",
    value: "Wert",
    unit: "Einheit",
    critLow: "Kritisch unter",
    warnLow: "Warnung unter",
    warnHigh: "Warnung über",
    critHigh: "Kritisch über",
    resetDefault: "Standard",
    changed: "angepasst",
    general: "Allgemein",
    apartmentName: "Name der Wohnung",
    staleMinutes: "Sensor gilt als still nach (Minuten)",
    staleHint: "Ein Sensor, der so lange nichts meldet, zählt als Sensorproblem und fliesst nicht in die Bewertung ein.",
    targets: "Alarm-Ziele",
    notifyServices: "Benachrichtigungsdienste",
    extraNotify: "Weitere Dienste (z. B. notify.telegram, durch Komma getrennt)",
    defaultSpeakers: "Standard-Lautsprecher",
    tts: "Text-to-Speech-Entität",
    sound: "Alarmton (Medien-URL oder media-source)",
    volume: "Lautstärke der Lautsprecher in % (0 = unverändert)",
    scripts: "Skripte ausführen",
    rules: "Alarmregeln",
    rulesHint: "Verzögerung: so lange muss der Zustand anhalten. Wiederholung: Abstand der Erinnerungen, 0 = nur einmal. Alle Zeiten in Minuten.",
    level_warning: "Warnung",
    level_critical: "Kritisch",
    level_sensor: "Sensorproblem",
    delay: "Verzögerung",
    repeat: "Wiederholung",
    ch_notify: "Benachrichtigung",
    ch_speaker: "Lautsprecher",
    ch_persistent: "Dauerhaft in HA",
    ch_script: "Skripte",
    recovery: "Meldung senden, wenn wieder alles normal ist",
    clearMinutes: "So lange normal, bevor entwarnt wird (Minuten)",
    quiet: "Ruhezeiten",
    quietEnabled: "Ruhezeiten verwenden",
    quietFrom: "Von",
    quietTo: "Bis",
    quietSpeaker: "Kritische Alarme auch in den Ruhezeiten sprechen",
    quietWarnings: "Warnungen auch in den Ruhezeiten senden",
    quietHint: "In den Ruhezeiten kommen kritische Alarme weiterhin als Benachrichtigung; Lautsprecher bleiben still, Warnungen warten bis zum Ende.",
    test: "Testen",
    testHint: "Sendet eine Testmeldung mit den gespeicherten Einstellungen der Stufe. Zuerst speichern.",
    testSent: "Testalarm gesendet",
    limitOrderError: "Die Grenzen müssen geordnet sein: kritisch unter ≤ Warnung unter ≤ Warnung über ≤ kritisch über ({type}, {metric}).",
    duplicateSensorError: "Im Raum «{room}» ist derselbe Sensor mehreren Werten zugeordnet.",
    noSensorHint: "Der Raum «{room}» ist aktiv, hat aber keinen Sensor.",
    fixFirst: "Bitte zuerst beheben:",
    type_bedroom: "Schlafzimmer",
    type_living_room: "Aufenthaltsraum",
    type_bathroom: "Badezimmer",
    type_kitchen: "Küche",
    type_office: "Arbeitszimmer",
    type_kids_room: "Kinderzimmer",
    type_hallway: "Flur",
    type_basement: "Keller",
    type_other: "Sonstiger Raum",
    m_temperature: "Temperatur",
    m_humidity: "Luftfeuchtigkeit",
    m_co2: "Kohlendioxid (CO₂)",
    m_nox: "NOx-Index",
    m_voc: "VOC-Index",
    m_pm03: "Partikel PM0.3",
    m_pm1: "Feinstaub PM1",
    m_pm25: "Feinstaub PM2.5",
    m_pm10: "Feinstaub PM10",
    index: "Index",
  },
  en: {
    title: "RoomFlow Health",
    tabRooms: "Rooms",
    tabTypes: "Room types",
    tabAlerts: "General & alerts",
    save: "Save",
    saved: "Saved",
    saving: "Saving …",
    unsaved: "Unsaved changes",
    loadError: "Could not be loaded",
    notLoaded: "RoomFlow Health is not loaded.",
    roomsIntro: "Enable the areas that should be monitored as rooms. Sensors and room type are suggested and can be changed. Rooms without a tick are prepared but not evaluated.",
    suggestRooms: "Enable rooms with detected sensors ({n})",
    noSuggestions: "No further rooms with detected sensors.",
    noFloor: "No floor",
    sensorsFound: "{n} sensors detected",
    roomType: "Room type",
    inApartment: "Part of the apartment",
    roomAlerts: "Alerts for this room",
    sensors: "Sensors",
    none: "– not assigned –",
    inThisRoom: "In this room",
    matching: "Matching sensors of other rooms",
    others: "All other sensors",
    autoAssign: "Assign automatically",
    autoAssignAll: "Detect again (overwrites)",
    speakers: "Speakers of this room",
    speakersHint: "Used for spoken alerts; without a selection the default speakers apply.",
    otherSpeakers: "More speakers",
    status_ok: "Good",
    status_warning: "Warning",
    status_critical: "Critical",
    status_unknown: "No data",
    sensorProblem: "Sensor problem",
    notAvailable: "unavailable",
    typesIntro: "Every room type has four limits per value: below “critical below” a value is critical, between “critical below” and “warning below” it is a warning, up to “warning above” everything is fine, above that it is a warning and from “critical above” critical. Empty fields are not used.",
    typeSelect: "Room type",
    typeBuiltin: "Built-in type: changes override the defaults, “Default” resets them.",
    typeCustom: "Custom room type",
    typeName: "Name",
    usedBy: "Used in {n} rooms",
    newType: "New room type",
    newTypeName: "Name of the new type",
    basedOn: "Copy the limits from",
    createType: "Create",
    deleteType: "Delete type",
    deleteConfirm: "Delete room type “{name}”? Rooms with this type are set to “Other room”.",
    value: "Value",
    unit: "Unit",
    critLow: "Critical below",
    warnLow: "Warning below",
    warnHigh: "Warning above",
    critHigh: "Critical above",
    resetDefault: "Default",
    changed: "changed",
    general: "General",
    apartmentName: "Name of the apartment",
    staleMinutes: "Sensor counts as silent after (minutes)",
    staleHint: "A sensor that reports nothing for this long counts as a sensor problem and is left out of the evaluation.",
    targets: "Alert targets",
    notifyServices: "Notification services",
    extraNotify: "More services (e.g. notify.telegram, comma separated)",
    defaultSpeakers: "Default speakers",
    tts: "Text-to-speech entity",
    sound: "Alert sound (media URL or media-source)",
    volume: "Speaker volume in % (0 = unchanged)",
    scripts: "Run scripts",
    rules: "Alert rules",
    rulesHint: "Delay: how long the condition must last. Repeat: interval between reminders, 0 = once. All times in minutes.",
    level_warning: "Warning",
    level_critical: "Critical",
    level_sensor: "Sensor problem",
    delay: "Delay",
    repeat: "Repeat",
    ch_notify: "Notification",
    ch_speaker: "Speaker",
    ch_persistent: "Persistent in HA",
    ch_script: "Scripts",
    recovery: "Send a message when everything is normal again",
    clearMinutes: "Normal for this long before the all-clear (minutes)",
    quiet: "Quiet hours",
    quietEnabled: "Use quiet hours",
    quietFrom: "From",
    quietTo: "Until",
    quietSpeaker: "Speak critical alerts during quiet hours too",
    quietWarnings: "Send warnings during quiet hours too",
    quietHint: "During quiet hours critical alerts are still sent as notifications; speakers stay silent and warnings wait until the end.",
    test: "Test",
    testHint: "Sends a test message with the saved settings of the level. Save first.",
    testSent: "Test alert sent",
    limitOrderError: "The limits must be ordered: critical below ≤ warning below ≤ warning above ≤ critical above ({type}, {metric}).",
    duplicateSensorError: "In room “{room}” the same sensor is assigned to more than one value.",
    noSensorHint: "Room “{room}” is active but has no sensor.",
    fixFirst: "Please fix first:",
    type_bedroom: "Bedroom",
    type_living_room: "Living room",
    type_bathroom: "Bathroom",
    type_kitchen: "Kitchen",
    type_office: "Office",
    type_kids_room: "Kids room",
    type_hallway: "Hallway",
    type_basement: "Basement",
    type_other: "Other room",
    m_temperature: "Temperature",
    m_humidity: "Humidity",
    m_co2: "Carbon dioxide (CO₂)",
    m_nox: "NOx index",
    m_voc: "VOC index",
    m_pm03: "Particles PM0.3",
    m_pm1: "Particulate matter PM1",
    m_pm25: "Particulate matter PM2.5",
    m_pm10: "Particulate matter PM10",
    index: "Index",
  },
};

export function translator(language) {
  const table = STRINGS[String(language || "en").toLowerCase().startsWith("de") ? "de" : "en"];
  return (key, vars) => {
    let text = table[key] ?? STRINGS.en[key] ?? key;
    for (const [name, value] of Object.entries(vars || {})) text = text.replace(`{${name}}`, value);
    return text;
  };
}

/* ------------------------------------------------------------------ DOM helpers */

function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith("on") && typeof value === "function") el.addEventListener(key.slice(2).toLowerCase(), value);
    else if (key === "class") el.className = value;
    else if (key in el) el[key] = value;
    else el.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child.nodeType ? child : document.createTextNode(String(child)));
  }
  return el;
}

const STYLES = `
:host { display: block; height: 100vh; height: 100dvh; overflow: auto; background: var(--primary-background-color, #fafafa);
  color: var(--primary-text-color, #212121); font-family: var(--paper-font-body1_-_font-family, Roboto, sans-serif); font-size: 14px;
  --line: var(--divider-color, #e0e0e0); --card: var(--card-background-color, #fff); --muted: var(--secondary-text-color, #727272);
  --accent: var(--primary-color, #03a9f4); --ok: var(--success-color, #43a047); --warn: var(--warning-color, #ffa600); --bad: var(--error-color, #db4437); }
* { box-sizing: border-box; }
.bar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 8px 16px; min-height: 56px; position: sticky; top: 0; z-index: 2;
  background: var(--app-header-background-color, var(--card)); color: var(--app-header-text-color, var(--primary-text-color)); border-bottom: 1px solid var(--line); }
.bar h1 { margin: 0; font-size: 20px; font-weight: 500; flex: 1; }
.bar ha-menu-button { display: none; margin-left: -8px; }
:host([narrow]) .bar ha-menu-button { display: inline-block; }
.note { color: var(--muted); }
.note.error { color: var(--bad); }
.tabs { display: flex; gap: 4px; padding: 0 16px; background: var(--card); border-bottom: 1px solid var(--line); overflow-x: auto; }
.tab { border: 0; border-bottom: 3px solid transparent; border-radius: 0; background: none; padding: 12px 14px; }
.tab.active { border-bottom-color: var(--accent); color: var(--accent); font-weight: 500; }
main { max-width: 1000px; margin: 0 auto; padding: 16px; }
button { font: inherit; cursor: pointer; color: var(--primary-text-color); background: var(--card); border: 1px solid var(--line); border-radius: 8px; padding: 8px 14px; min-height: 36px; }
button.primary { background: var(--accent); border-color: var(--accent); color: var(--text-primary-color, #fff); }
button.link { border: 0; background: none; color: var(--accent); padding: 4px 8px; }
button:disabled { opacity: .5; cursor: default; }
input[type=text], input[type=number], input[type=time], select { font: inherit; color: inherit; background: var(--card); border: 1px solid var(--line); border-radius: 8px; padding: 7px 10px; min-height: 36px; max-width: 100%; }
input[type=number] { width: 100px; }
label { display: flex; align-items: center; gap: 8px; }
.card { background: var(--card); border: 1px solid var(--line); border-radius: 12px; margin: 8px 0; }
.card > header { display: flex; align-items: center; gap: 10px; padding: 10px 14px; }
.card > header .name { flex: 1; min-width: 0; font-weight: 500; }
.card > header .name small { color: var(--muted); font-weight: 400; margin-left: 8px; }
.card .body { padding: 4px 14px 14px; border-top: 1px solid var(--line); }
.chip { display: inline-flex; align-items: center; gap: 6px; padding: 2px 10px; border-radius: 12px; border: 1px solid var(--c, var(--line)); font-size: .9em; }
.chip i { width: 8px; height: 8px; border-radius: 50%; background: var(--c, var(--muted)); }
.floor { margin: 20px 0 4px; font-weight: 500; color: var(--muted); }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 10px 16px; margin-top: 10px; }
.field { display: flex; flex-direction: column; gap: 4px; }
.field > span, .section > h3 { color: var(--muted); }
.field select { width: 100%; }
.live { color: var(--muted); font-size: .9em; }
.section { margin: 16px 0; }
.section > h3 { margin: 0 0 8px; font-size: 15px; font-weight: 500; color: var(--primary-text-color); }
.checks { display: flex; flex-wrap: wrap; gap: 4px 16px; }
.checks label { min-width: 220px; }
table { border-collapse: collapse; width: 100%; }
th, td { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--line); vertical-align: middle; }
th { color: var(--muted); font-weight: 400; }
tr.bad input { border-color: var(--bad); }
.row { display: flex; flex-wrap: wrap; gap: 8px 16px; align-items: center; margin: 8px 0; }
.problems { border-left: 4px solid var(--bad); padding: 8px 12px; margin: 8px 0; background: var(--card); border-radius: 4px; }
.hint { border-left: 4px solid var(--warn); padding: 8px 12px; margin: 8px 0; background: var(--card); border-radius: 4px; }
details > summary { cursor: pointer; color: var(--muted); margin: 6px 0; }
`;

let pendingDraft = null;

/* ------------------------------------------------------------------ panel */

class RoomFlowHealthPanel extends HTMLElement {
  constructor() {
    super();
    this._root = this.attachShadow({ mode: "open" });
    this._hass = null;
    this._narrow = false;
    this._tab = "rooms";
    this._open = new Set();
    this._type = "bedroom";
    this._data = null;
    this._cfg = null;
    this._baseline = "";
    this._message = "";
    this._error = "";
    this._poll = null;
    this._beforeUnload = (event) => {
      if (this._dirty()) {
        event.preventDefault();
        event.returnValue = "";
      }
    };
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    this._t = translator(hass.language);
    if (first) this._load();
  }

  set narrow(value) {
    this._narrow = Boolean(value);
    this.toggleAttribute("narrow", this._narrow);
  }

  set route(_value) {}

  set panel(_value) {}

  connectedCallback() {
    window.addEventListener("beforeunload", this._beforeUnload);
    this._poll = setInterval(() => this._refreshStatus(), POLL_MS);
  }

  disconnectedCallback() {
    window.removeEventListener("beforeunload", this._beforeUnload);
    clearInterval(this._poll);
    pendingDraft = this._dirty() ? this._cfg : null;
  }

  _dirty() {
    return Boolean(this._cfg) && JSON.stringify(this._cfg) !== this._baseline;
  }

  async _load() {
    try {
      this._data = await this._hass.callWS({ type: "roomflow_health/get_state" });
    } catch (err) {
      this._error = err && err.code === "not_loaded" ? this._t("notLoaded") : `${this._t("loadError")}: ${(err && err.message) || err}`;
      this._render();
      return;
    }
    this._baseline = JSON.stringify(this._data.config);
    this._cfg = pendingDraft || clone(this._data.config);
    pendingDraft = null;
    this._render();
  }

  async _refreshStatus() {
    if (!this._data || !this._hass) return;
    try {
      this._data.status = await this._hass.callWS({ type: "roomflow_health/get_status" });
    } catch (_err) {
      return;
    }
    this._updateLive();
  }

  _updateLive() {
    const rooms = Object.fromEntries((this._data.status.rooms || []).map((room) => [room.id, room]));
    for (const el of this._root.querySelectorAll("[data-live]")) {
      const [kind, areaId, metric] = el.dataset.live.split("|");
      const room = rooms[areaId];
      if (kind === "room") this._fillStatus(el, room);
      else if (kind === "value") el.textContent = this._valueText(room && room.metrics[metric]);
    }
  }

  _valueText(entry) {
    if (!entry) return "";
    if (entry.sensor !== "ok" && entry.value === null) return this._t("notAvailable");
    const unit = entry.unit ? ` ${entry.unit}` : "";
    return `${entry.value}${unit}`;
  }

  _fillStatus(el, room) {
    const colors = { ok: "var(--ok)", warning: "var(--warn)", critical: "var(--bad)", unknown: "var(--muted)" };
    el.replaceChildren();
    if (!room) return;
    el.style.setProperty("--c", colors[room.health] || colors.unknown);
    const extra = room.sensor_issues.length ? ` · ${this._t("sensorProblem")}` : "";
    el.append(h("i"), `${this._t(`status_${room.health}`)}${room.score == null ? "" : ` ${room.score}`}${extra}`);
  }

  /* ---------------------------------------------------------------- state changes */

  _touch() {
    this._message = "";
    this._error = "";
    this._updateBar();
  }

  async _save() {
    const blocking = checkConfig(this._cfg, this._data.defaults, this._data.metrics).filter((p) => !p.hint);
    if (blocking.length) {
      this._error = this._problemText(blocking[0]);
      this._updateBar();
      return;
    }
    this._message = this._t("saving");
    this._updateBar();
    try {
      const result = await this._hass.callWS({ type: "roomflow_health/save_config", config: this._cfg });
      this._cfg = clone(result.config);
      this._baseline = JSON.stringify(result.config);
      this._message = this._t("saved");
      this._error = "";
      this._data.status = await this._hass.callWS({ type: "roomflow_health/get_status" });
    } catch (err) {
      this._message = "";
      this._error = (err && err.message) || String(err);
    }
    this._render();
  }

  _problemText(problem) {
    const t = this._t;
    if (problem.code === "limitOrder") return t("limitOrderError", { type: this._typeName(problem.typeId), metric: t(`m_${problem.metric}`) });
    const room = this._areaName(problem.areaId);
    return problem.code === "duplicateSensor" ? t("duplicateSensorError", { room }) : t("noSensorHint", { room });
  }

  _areaName(areaId) {
    const area = this._data.discovery.areas[areaId];
    return area ? area.name : areaId;
  }

  _typeName(typeId) {
    const custom = this._cfg.types[typeId];
    return custom && custom.name ? custom.name : this._t(`type_${typeId}`);
  }

  _typeIds() {
    return [...this._data.room_types, ...Object.keys(this._cfg.types).filter(isCustomType)];
  }

  /* ---------------------------------------------------------------- rendering */

  _render() {
    const t = this._t;
    this._root.replaceChildren(h("style", {}, STYLES));
    if (!this._data) {
      this._root.append(h("main", {}, h("p", { class: this._error ? "note error" : "note" }, this._error || "…")));
      return;
    }
    this._saveButton = h("button", { class: "primary", onclick: () => this._save() }, t("save"));
    this._status = h("span", { class: "note" });
    const menu = h("ha-menu-button");
    menu.hass = this._hass;
    menu.narrow = this._narrow;
    this._root.append(
      h("div", { class: "bar" }, menu, h("h1", {}, t("title")), this._status, this._saveButton),
      h(
        "div",
        { class: "tabs" },
        ...[["rooms", "tabRooms"], ["types", "tabTypes"], ["alerts", "tabAlerts"]].map(([id, key]) =>
          h("button", { class: `tab${this._tab === id ? " active" : ""}`, onclick: () => ((this._tab = id), this._render()) }, t(key)),
        ),
      ),
      h("main", {}, this[`_${this._tab}Tab`]()),
    );
    this._updateBar();
    this._updateLive();
  }

  _updateBar() {
    if (!this._status) return;
    const dirty = this._dirty();
    this._status.className = this._error ? "note error" : "note";
    this._status.textContent = this._error || this._message || (dirty ? this._t("unsaved") : "");
    this._saveButton.disabled = !dirty;
  }

  /* ---- rooms tab */

  _roomsTab() {
    const t = this._t;
    const disc = this._data.discovery;
    const suggested = suggestedAreas(this._cfg, disc);
    const floors = [...disc.floors.map((f) => ({ id: f.id, name: f.name })), { id: null, name: t("noFloor") }];
    const groups = floors
      .map((floor) => ({
        floor,
        areas: Object.entries(disc.areas)
          .filter(([, area]) => (area.floor_id || null) === floor.id)
          .sort((a, b) => a[1].name.localeCompare(b[1].name)),
      }))
      .filter((group) => group.areas.length);
    return [
      h("p", { class: "note" }, t("roomsIntro")),
      h(
        "div",
        { class: "row" },
        suggested.length
          ? h("button", { onclick: () => this._enableSuggested(suggested) }, t("suggestRooms", { n: suggested.length }))
          : h("span", { class: "note" }, t("noSuggestions")),
      ),
      this._problems(),
      ...groups.map((group) => [
        h("div", { class: "floor" }, group.floor.name),
        ...group.areas.map(([areaId, area]) => this._roomCard(areaId, area)),
      ]),
    ];
  }

  _problems() {
    const problems = checkConfig(this._cfg, this._data.defaults, this._data.metrics);
    const errors = problems.filter((p) => !p.hint);
    const hints = problems.filter((p) => p.hint);
    return [
      errors.length ? h("div", { class: "problems" }, this._t("fixFirst"), h("ul", {}, ...errors.map((p) => h("li", {}, this._problemText(p))))) : null,
      hints.length ? h("div", { class: "hint" }, h("ul", {}, ...hints.map((p) => h("li", {}, this._problemText(p))))) : null,
    ];
  }

  _enableSuggested(areaIds) {
    for (const areaId of areaIds) this._cfg.rooms[areaId] = newRoom(this._data.discovery.areas[areaId].suggest);
    this._touch();
    this._render();
  }

  _roomCard(areaId, area) {
    const t = this._t;
    const room = this._cfg.rooms[areaId];
    const open = Boolean(room) && this._open.has(areaId);
    const found = Object.keys(area.suggest.sensors).length;
    const enable = h("input", {
      type: "checkbox",
      checked: Boolean(room && room.enabled),
      onchange: (event) => {
        if (!this._cfg.rooms[areaId]) {
          this._cfg.rooms[areaId] = newRoom(area.suggest);
          this._open.add(areaId);
        }
        this._cfg.rooms[areaId].enabled = event.target.checked;
        this._touch();
        this._render();
      },
    });
    const status = h("span", { class: "chip", "data-live": `room|${areaId}` });
    return h(
      "div",
      { class: "card" },
      h(
        "header",
        {},
        h("label", {}, enable),
        h("div", { class: "name" }, area.name, h("small", {}, room ? this._typeName(room.type) : t("sensorsFound", { n: found }))),
        room && room.enabled ? status : null,
        room
          ? h("button", { class: "link", onclick: () => ((open ? this._open.delete(areaId) : this._open.add(areaId)), this._render()) }, open ? "▲" : "▼")
          : null,
      ),
      open ? this._roomBody(areaId, area, room) : null,
    );
  }

  _roomBody(areaId, area, room) {
    const t = this._t;
    const disc = this._data.discovery;
    const typeSelect = h(
      "select",
      { onchange: (event) => ((room.type = event.target.value), this._touch()) },
      ...this._typeIds().map((id) => h("option", { value: id, selected: id === room.type }, this._typeName(id))),
    );
    const checkbox = (label, key) =>
      h("label", {}, h("input", { type: "checkbox", checked: room[key], onchange: (event) => ((room[key] = event.target.checked), this._touch()) }), label);
    const sensorField = (metric) => {
      const unit = this._data.units[metric];
      const select = h("select", { onchange: (event) => ((room.sensors[metric] = event.target.value), this._touch()) }, h("option", { value: "" }, t("none")));
      const inRoom = disc.sensors.filter((s) => s.area_id === areaId);
      const matching = disc.sensors.filter((s) => s.area_id !== areaId && s.metric === metric);
      const rest = disc.sensors.filter((s) => s.area_id !== areaId && s.metric !== metric);
      const current = room.sensors[metric];
      for (const [label, list] of [[t("inThisRoom"), inRoom], [t("matching"), matching], [t("others"), rest]]) {
        if (!list.length) continue;
        select.append(
          h("optgroup", { label }, ...list.map((s) => h("option", { value: s.entity_id, selected: s.entity_id === current }, `${s.name} · ${s.entity_id}${s.unit ? ` (${s.unit})` : ""}`))),
        );
      }
      if (current && !disc.sensors.some((s) => s.entity_id === current)) select.append(h("option", { value: current, selected: true }, current));
      return h("div", { class: "field" }, h("span", {}, `${t(`m_${metric}`)}${unit ? ` (${unit})` : ""}`), select, h("span", { class: "live", "data-live": `value|${areaId}|${metric}` }));
    };
    const speakerLabel = (p) => h("label", {}, h("input", { type: "checkbox", checked: room.speakers.includes(p.entity_id), onchange: (event) => this._toggle(room.speakers, p.entity_id, event.target.checked) }), p.name);
    const roomSpeakers = disc.media_players.filter((p) => p.area_id === areaId);
    const otherSpeakers = disc.media_players.filter((p) => p.area_id !== areaId);
    return h(
      "div",
      { class: "body" },
      h("div", { class: "grid" }, h("div", { class: "field" }, h("span", {}, t("roomType")), typeSelect), h("div", { class: "field" }, checkbox(t("inApartment"), "in_apartment"), checkbox(t("roomAlerts"), "alerts"))),
      h("div", { class: "section" }, h("h3", {}, t("sensors")), h("div", { class: "grid" }, ...this._data.metrics.map(sensorField))),
      h(
        "div",
        { class: "row" },
        h("button", { onclick: () => (autoAssign(room, area.suggest, false), this._touch(), this._render()) }, t("autoAssign")),
        h("button", { onclick: () => (autoAssign(room, area.suggest, true), this._touch(), this._render()) }, t("autoAssignAll")),
      ),
      h(
        "div",
        { class: "section" },
        h("h3", {}, t("speakers")),
        h("p", { class: "note" }, t("speakersHint")),
        h("div", { class: "checks" }, ...roomSpeakers.map(speakerLabel)),
        otherSpeakers.length ? h("details", {}, h("summary", {}, t("otherSpeakers")), h("div", { class: "checks" }, ...otherSpeakers.map(speakerLabel))) : null,
      ),
    );
  }

  _toggle(list, value, on) {
    const index = list.indexOf(value);
    if (on && index < 0) list.push(value);
    if (!on && index >= 0) list.splice(index, 1);
    this._touch();
  }

  /* ---- room types tab */

  _typesTab() {
    const t = this._t;
    const cfg = this._cfg;
    const ids = this._typeIds();
    if (!ids.includes(this._type)) this._type = "other";
    const typeId = this._type;
    const custom = isCustomType(typeId);
    const used = roomsUsingType(cfg, typeId);
    const select = h("select", { onchange: (event) => ((this._type = event.target.value), this._render()) }, ...ids.map((id) => h("option", { value: id, selected: id === typeId }, this._typeName(id))));
    const nameInput = custom
      ? h("input", { type: "text", maxLength: MAX_NAME, value: cfg.types[typeId].name, onchange: (event) => ((cfg.types[typeId].name = event.target.value), this._touch()) })
      : null;
    const rows = this._data.metrics.map((metric) => this._limitRow(typeId, metric, custom));
    return [
      h("p", { class: "note" }, t("typesIntro")),
      h("div", { class: "row" }, h("label", {}, t("typeSelect"), select), custom ? h("label", {}, t("typeName"), nameInput) : null, h("span", { class: "note" }, t("usedBy", { n: used }))),
      h("p", { class: "note" }, custom ? t("typeCustom") : t("typeBuiltin")),
      h(
        "table",
        {},
        h("thead", {}, h("tr", {}, ...["value", "unit", "critLow", "warnLow", "warnHigh", "critHigh"].map((key) => h("th", {}, t(key))), h("th"))),
        h("tbody", {}, ...rows),
      ),
      custom
        ? h("div", { class: "row" }, h("button", { onclick: () => this._deleteType(typeId) }, t("deleteType")))
        : null,
      this._newTypeForm(),
    ];
  }

  _limitRow(typeId, metric, custom) {
    const t = this._t;
    const cfg = this._cfg;
    const defaults = this._data.defaults;
    const limits = effectiveLimits(cfg, defaults, typeId, metric);
    const changed = !custom && Boolean(cfg.types[typeId] && cfg.types[typeId].limits[metric]);
    const row = h("tr", { class: limitsOrdered(limits) ? "" : "bad" });
    const inputs = LIMIT_KEYS.map((key) => {
      const base = (defaults[typeId] || defaults.other)[metric][key];
      return h("input", {
        type: "number",
        step: "any",
        value: limits[key] ?? "",
        placeholder: custom || base === null ? "" : String(base),
        onchange: (event) => {
          const raw = event.target.value.trim().replace(",", ".");
          setLimit(cfg, defaults, typeId, metric, key, raw === "" ? null : Number(raw));
          this._touch();
          this._render();
        },
      });
    });
    row.append(
      h("td", {}, t(`m_${metric}`), changed ? h("span", { class: "chip", style: "margin-left:8px" }, t("changed")) : null),
      h("td", { class: "note" }, this._data.units[metric] || t("index")),
      ...inputs.map((input) => h("td", {}, input)),
      h("td", {}, changed ? h("button", { class: "link", onclick: () => (resetLimits(cfg, defaults, typeId, metric), this._touch(), this._render()) }, t("resetDefault")) : null),
    );
    return row;
  }

  _newTypeForm() {
    const t = this._t;
    const name = h("input", { type: "text", maxLength: MAX_NAME, placeholder: t("newTypeName") });
    const base = h("select", {}, ...this._typeIds().map((id) => h("option", { value: id, selected: id === "other" }, this._typeName(id))));
    return h(
      "div",
      { class: "section" },
      h("h3", {}, t("newType")),
      h(
        "div",
        { class: "row" },
        name,
        h("label", {}, t("basedOn"), base),
        h(
          "button",
          {
            onclick: () => {
              if (!name.value.trim()) return;
              this._type = createType(this._cfg, this._data.defaults, this._data.metrics, name.value, base.value);
              this._touch();
              this._render();
            },
          },
          t("createType"),
        ),
      ),
    );
  }

  _deleteType(typeId) {
    if (!window.confirm(this._t("deleteConfirm", { name: this._typeName(typeId) }))) return;
    deleteType(this._cfg, typeId);
    this._type = "other";
    this._touch();
    this._render();
  }

  /* ---- alerts tab */

  _alertsTab() {
    const t = this._t;
    const cfg = this._cfg;
    const alerts = cfg.alerts;
    const disc = this._data.discovery;
    const text = (label, get, set, props = {}) =>
      h("label", { class: "field" }, h("span", {}, label), h("input", { type: "text", value: get(), onchange: (event) => (set(event.target.value), this._touch()), ...props }));
    const number = (label, get, set) =>
      h("label", {}, label, h("input", { type: "number", min: "0", step: "1", value: get(), onchange: (event) => (set(Number(event.target.value) || 0), this._touch()) }));
    const check = (label, get, set) => h("label", {}, h("input", { type: "checkbox", checked: get(), onchange: (event) => (set(event.target.checked), this._touch()) }), label);
    const list = (label, items, selected, nameOf = (item) => item.name) =>
      h("div", { class: "section" }, h("h3", {}, label), h("div", { class: "checks" }, ...items.map((item) => h("label", {}, h("input", { type: "checkbox", checked: selected.includes(item.entity_id ?? item), onchange: (event) => this._toggle(selected, item.entity_id ?? item, event.target.checked) }), nameOf(item)))));
    const known = new Set(disc.notify_services);
    const extra = alerts.notify_services.filter((service) => !known.has(service));
    const select = (label, options, get, set) =>
      h("label", { class: "field" }, h("span", {}, label), h("select", { onchange: (event) => (set(event.target.value), this._touch()) }, h("option", { value: "" }, t("none")), ...options.map((o) => h("option", { value: o.entity_id, selected: o.entity_id === get() }, `${o.name} · ${o.entity_id}`))));
    return [
      h(
        "div",
        { class: "section" },
        h("h3", {}, t("general")),
        h("div", { class: "row" }, text(t("apartmentName"), () => cfg.apartment_name, (v) => (cfg.apartment_name = v), { maxLength: MAX_NAME }), number(t("staleMinutes"), () => cfg.stale_minutes, (v) => (cfg.stale_minutes = v))),
        h("p", { class: "note" }, t("staleHint")),
      ),
      h("div", { class: "section" }, h("h3", {}, t("targets"))),
      list(t("notifyServices"), disc.notify_services.map((service) => ({ entity_id: service, name: service })), alerts.notify_services),
      text(t("extraNotify"), () => extra.join(", "), (value) => {
        alerts.notify_services = alerts.notify_services.filter((s) => known.has(s)).concat(value.split(",").map((s) => s.trim()).filter(Boolean));
      }),
      list(t("defaultSpeakers"), disc.media_players, alerts.speakers),
      h("div", { class: "grid" }, select(t("tts"), disc.tts, () => alerts.tts_entity, (v) => (alerts.tts_entity = v)), text(t("sound"), () => alerts.sound_media, (v) => (alerts.sound_media = v)), number(t("volume"), () => alerts.volume, (v) => (alerts.volume = Math.min(100, v)))),
      list(t("scripts"), disc.scripts, alerts.scripts),
      h(
        "div",
        { class: "section" },
        h("h3", {}, t("rules")),
        h("p", { class: "note" }, t("rulesHint")),
        h("table", {}, h("tbody", {}, ...LEVELS.map((level) => this._levelRow(level, number)))),
        h("div", { class: "row" }, check(t("recovery"), () => alerts.recovery, (v) => (alerts.recovery = v)), number(t("clearMinutes"), () => alerts.clear_minutes, (v) => (alerts.clear_minutes = v))),
      ),
      h(
        "div",
        { class: "section" },
        h("h3", {}, t("quiet")),
        h("p", { class: "note" }, t("quietHint")),
        h(
          "div",
          { class: "row" },
          check(t("quietEnabled"), () => alerts.quiet.enabled, (v) => (alerts.quiet.enabled = v)),
          h("label", {}, t("quietFrom"), h("input", { type: "time", value: alerts.quiet.start, onchange: (event) => ((alerts.quiet.start = event.target.value), this._touch()) })),
          h("label", {}, t("quietTo"), h("input", { type: "time", value: alerts.quiet.end, onchange: (event) => ((alerts.quiet.end = event.target.value), this._touch()) })),
        ),
        h("div", { class: "row" }, check(t("quietSpeaker"), () => alerts.quiet.speaker, (v) => (alerts.quiet.speaker = v)), check(t("quietWarnings"), () => alerts.quiet.warnings, (v) => (alerts.quiet.warnings = v))),
      ),
      h(
        "div",
        { class: "section" },
        h("h3", {}, t("test")),
        h("p", { class: "note" }, t("testHint")),
        h("div", { class: "row" }, ...LEVELS.map((level) => h("button", { onclick: () => this._test(level) }, t(`level_${level}`)))),
      ),
    ];
  }

  _levelRow(level, number) {
    const t = this._t;
    const rule = this._cfg.alerts.levels[level];
    return h(
      "tr",
      {},
      h("td", {}, h("b", {}, t(`level_${level}`))),
      h("td", {}, h("div", { class: "checks" }, ...CHANNELS.map((channel) => h("label", {}, h("input", { type: "checkbox", checked: rule.channels.includes(channel), onchange: (event) => this._toggle(rule.channels, channel, event.target.checked) }), t(`ch_${channel}`))))),
      h("td", {}, number(t("delay"), () => rule.delay, (v) => (rule.delay = v))),
      h("td", {}, number(t("repeat"), () => rule.repeat, (v) => (rule.repeat = v))),
    );
  }

  async _test(level) {
    const area = Object.entries(this._cfg.rooms).find(([, room]) => room.enabled);
    try {
      await this._hass.callWS({ type: "roomflow_health/test_alert", level, ...(area ? { area_id: area[0] } : {}) });
      this._message = this._t("testSent");
      this._error = "";
    } catch (err) {
      this._error = (err && err.message) || String(err);
    }
    this._updateBar();
  }
}

if (!customElements.get("roomflow-health-panel")) customElements.define("roomflow-health-panel", RoomFlowHealthPanel);
