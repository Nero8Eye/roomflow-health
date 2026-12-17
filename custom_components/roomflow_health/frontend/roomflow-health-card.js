/* RoomFlow Health dashboard card: apartment score, alerts and every room with its health values. */

const DOMAIN = "roomflow_health";

const STRINGS = {
  de: {
    cardName: "RoomFlow Health",
    cardDescription: "Luftqualität und Raumklima pro Raum mit Warnungen und Sensorstatus.",
    noRooms: "Noch keine Räume eingerichtet. Aktiviere Räume im Panel «RoomFlow Health» in der Seitenleiste.",
    notLoaded: "RoomFlow Health ist nicht geladen.",
    allGood: "Alles in Ordnung",
    noData: "Keine Daten",
    critical: "kritisch",
    warnings: "Warnungen",
    warning: "Warnung",
    sensorProblems: "Sensorproblem(e)",
    rooms: "Räume",
    otherRooms: "Ausserhalb der Wohnung",
    level_ok: "Gut",
    level_warning: "Warnung",
    level_critical: "Kritisch",
    level_unknown: "Keine Daten",
    high: "zu hoch",
    low: "zu niedrig",
    sensor_offline: "Sensor nicht erreichbar",
    sensor_stale: "Sensor meldet nichts mehr",
    sensor_invalid: "Sensor liefert keine verwertbaren Werte",
    alertsOff: "Alarme ausgeschaltet",
    quietNow: "Ruhezeit",
    snoozedUntil: "Stumm bis {time}",
    snooze: "Stumm 1 h",
    acknowledge: "Quittieren",
    clearSnooze: "Aufheben",
    goodRange: "Gut",
    showDetails: "Details",
    title: "Titel",
    show_other_rooms: "Räume ausserhalb der Wohnung anzeigen",
    group_by_floor: "Nach Etage gruppieren",
    compact: "Kompakt (kleine Raumkacheln, Werte erst beim Antippen)",
    collapsed: "Eingeklappt (Liste erst beim Antippen)",
    metric_temperature: "Temperatur",
    metric_humidity: "Luftfeuchtigkeit",
    metric_co2: "CO₂",
    metric_nox: "NOx-Index",
    metric_voc: "VOC-Index",
    metric_pm03: "PM0.3",
    metric_pm1: "PM1",
    metric_pm25: "PM2.5",
    metric_pm10: "PM10",
  },
  en: {
    cardName: "RoomFlow Health",
    cardDescription: "Air quality and room climate per room with warnings and sensor status.",
    noRooms: "No rooms set up yet. Enable rooms in the RoomFlow Health panel in the sidebar.",
    notLoaded: "RoomFlow Health is not loaded.",
    allGood: "Everything is fine",
    noData: "No data",
    critical: "critical",
    warnings: "warnings",
    warning: "warning",
    sensorProblems: "sensor problem(s)",
    rooms: "rooms",
    otherRooms: "Outside the apartment",
    level_ok: "Good",
    level_warning: "Warning",
    level_critical: "Critical",
    level_unknown: "No data",
    high: "too high",
    low: "too low",
    sensor_offline: "Sensor unreachable",
    sensor_stale: "Sensor has stopped reporting",
    sensor_invalid: "Sensor reports unusable values",
    alertsOff: "Alerts switched off",
    quietNow: "Quiet hours",
    snoozedUntil: "Silenced until {time}",
    snooze: "Silence 1 h",
    acknowledge: "Acknowledge",
    clearSnooze: "Cancel",
    goodRange: "Good",
    showDetails: "Details",
    title: "Title",
    show_other_rooms: "Show rooms outside the apartment",
    group_by_floor: "Group by floor",
    compact: "Compact (small room tiles, values on tap)",
    collapsed: "Collapsed (list on tap)",
    metric_temperature: "Temperature",
    metric_humidity: "Humidity",
    metric_co2: "CO₂",
    metric_nox: "NOx index",
    metric_voc: "VOC index",
    metric_pm03: "PM0.3",
    metric_pm1: "PM1",
    metric_pm25: "PM2.5",
    metric_pm10: "PM10",
  },
};

const LEVEL_COLOR = {
  ok: "var(--success-color, #43a047)",
  warning: "var(--warning-color, #ffa600)",
  critical: "var(--error-color, #db4437)",
  unknown: "var(--disabled-color, #9e9e9e)",
};

const METRIC_ICONS = {
  temperature: "mdi:thermometer",
  humidity: "mdi:water-percent",
  co2: "mdi:molecule-co2",
  nox: "mdi:smog",
  voc: "mdi:flask-outline",
  pm03: "mdi:grain",
  pm1: "mdi:blur",
  pm25: "mdi:blur",
  pm10: "mdi:blur",
};

const ROOM_ICONS = {
  bedroom: "mdi:bed",
  living_room: "mdi:sofa",
  bathroom: "mdi:shower",
  kitchen: "mdi:silverware-fork-knife",
  office: "mdi:desk",
  kids_room: "mdi:teddy-bear",
  hallway: "mdi:door",
  basement: "mdi:stairs-down",
  other: "mdi:home-outline",
};

const SENSOR_ICONS = { offline: "mdi:wifi-off", stale: "mdi:clock-alert-outline", invalid: "mdi:alert-circle-outline" };

const LEVEL_ORDER = { critical: 0, warning: 1, ok: 2, unknown: 3 };

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

function languageOf(hass) {
  const code = (hass && (hass.language || (hass.locale && hass.locale.language))) || "en";
  return code.toLowerCase().startsWith("de") ? "de" : "en";
}

function makeTranslator(lang) {
  const table = STRINGS[lang] || STRINGS.en;
  return (key, vars) => {
    let text = table[key] ?? STRINGS.en[key] ?? key;
    for (const [name, value] of Object.entries(vars || {})) text = text.replace(`{${name}}`, value);
    return text;
  };
}

function formatNumber(value, lang) {
  if (value === null || value === undefined) return "–";
  return Number(value).toLocaleString(lang, { maximumFractionDigits: Math.abs(value) >= 100 ? 0 : 1 });
}

function formatValue(entry, lang) {
  if (!entry || entry.value === null || entry.value === undefined) return "–";
  const unit = entry.unit ? ` ${entry.unit}` : "";
  return `${formatNumber(entry.value, lang)}${unit}`;
}

/* Text of the good range of a metric, e.g. "40–60 %" or "≤ 1000 ppm". */
function goodRange(entry, lang) {
  const { low_warn: low, high_warn: high } = entry.limits || {};
  const unit = entry.unit ? ` ${entry.unit}` : "";
  if (low != null && high != null) return `${formatNumber(low, lang)}–${formatNumber(high, lang)}${unit}`;
  if (high != null) return `≤ ${formatNumber(high, lang)}${unit}`;
  if (low != null) return `≥ ${formatNumber(low, lang)}${unit}`;
  return "–";
}

/* The level shown for a metric: a sensor problem hides the (unusable) value level. */
function shownLevel(entry) {
  return entry.sensor === "ok" ? entry.level : "unknown";
}

function ring(score, level) {
  const circumference = 2 * Math.PI * 26;
  const offset = score == null ? circumference : circumference * (1 - score / 100);
  return `<svg class="ring" viewBox="0 0 64 64" aria-hidden="true">
    <circle cx="32" cy="32" r="26" class="ring-bg"/>
    <circle cx="32" cy="32" r="26" class="ring-fg" style="stroke:${LEVEL_COLOR[level] || LEVEL_COLOR.unknown}"
      stroke-dasharray="${circumference.toFixed(2)}" stroke-dashoffset="${offset.toFixed(2)}" transform="rotate(-90 32 32)"/>
    <text x="32" y="38" text-anchor="middle" class="ring-text">${score == null ? "–" : score}</text>
  </svg>`;
}

const STYLE = `
  :host { display: block; }
  ha-card { padding: 16px; }
  .head { display: flex; align-items: center; gap: 16px; flex-wrap: wrap; }
  .head-text { flex: 1; min-width: 160px; }
  .title { font-size: 1.25em; font-weight: 500; }
  .summary { color: var(--secondary-text-color); margin-top: 2px; }
  .ring { width: 64px; height: 64px; flex: none; }
  .ring-bg { fill: none; stroke: var(--divider-color, #ddd); stroke-width: 6; }
  .ring-fg { fill: none; stroke-width: 6; stroke-linecap: round; transition: stroke-dashoffset .4s; }
  .ring-text { fill: var(--primary-text-color); font-size: 20px; font-weight: 500; }
  .alerts { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 12px; color: var(--secondary-text-color); }
  button { font: inherit; cursor: pointer; border: 1px solid var(--divider-color, #ccc); border-radius: 16px; padding: 4px 12px;
    background: var(--card-background-color, #fff); color: var(--primary-text-color); }
  button:hover { background: var(--secondary-background-color, #f4f4f4); }
  .notes { margin-top: 12px; display: flex; flex-direction: column; gap: 6px; }
  .note { display: flex; align-items: center; gap: 8px; padding: 6px 10px; border-radius: 8px;
    border-left: 4px solid var(--c); background: var(--secondary-background-color, #f4f4f4); }
  .note ha-icon { color: var(--c); --mdc-icon-size: 20px; flex: none; }
  .section { margin: 18px 0 8px; font-weight: 500; color: var(--secondary-text-color); }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 12px; }
  .tile { border-radius: 12px; border: 1px solid var(--divider-color, #ddd); border-top: 4px solid var(--c); padding: 10px 12px; }
  .tile-head { display: flex; align-items: center; gap: 8px; cursor: pointer; }
  .tile-head ha-icon { color: var(--c); flex: none; }
  .tile-name { flex: 1; min-width: 0; }
  .tile-name b { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .tile-name small { color: var(--secondary-text-color); }
  .score { font-weight: 500; color: var(--c); }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
  .chip { display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px; border-radius: 12px; font-size: .9em;
    border: 1px solid var(--c); color: var(--primary-text-color); cursor: pointer; }
  .chip ha-icon { --mdc-icon-size: 16px; color: var(--c); }
  .chip.sensor { border-style: dashed; color: var(--secondary-text-color); }
  .details { margin-top: 8px; border-top: 1px solid var(--divider-color, #ddd); padding-top: 6px; }
  .row { display: grid; grid-template-columns: 1fr auto; gap: 2px 8px; padding: 4px 0; cursor: pointer; }
  .row .meta { grid-column: 1 / -1; font-size: .85em; color: var(--secondary-text-color); }
  .row .val { font-weight: 500; color: var(--c); }
  .message { padding: 16px; color: var(--secondary-text-color); }
  .slim { padding: 10px 16px; }
  .slim .head { flex-wrap: nowrap; gap: 12px; cursor: pointer; }
  .slim .head-text { min-width: 0; }
  .slim .title { font-size: 1.05em; }
  .slim .ring { width: 40px; height: 40px; }
  .slim .ring-text { font-size: 22px; }
  .slim .chevron { flex: none; color: var(--secondary-text-color); }
  .slim .body { margin-top: 4px; }
  .dense .grid { grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 8px; }
  .dense .tile { border-radius: 10px; border-top-width: 3px; padding: 6px 8px; }
  .dense .tile-head { gap: 6px; }
  .dense .tile-head ha-icon { --mdc-icon-size: 18px; }
  .dense .tile-name { font-size: .92em; }
  .dense .tile-name small { display: none; }
  .dense .section { margin: 12px 0 6px; font-size: .9em; }
  .dense .notes { margin-top: 8px; gap: 4px; }
  .dense .note { padding: 4px 8px; font-size: .92em; }
`;

class RoomFlowHealthCard extends HTMLElement {
  constructor() {
    super();
    this._config = {};
    this._status = null;
    this._error = null;
    this._expanded = new Set();
    this._open = false;
    this._unsub = null;
    this._subscribing = false;
    this._root = this.attachShadow({ mode: "open" });
    this._root.addEventListener("click", (event) => this._onClick(event));
  }

  static getConfigElement() {
    return document.createElement("roomflow-health-card-editor");
  }

  static getStubConfig() {
    return {};
  }

  setConfig(config) {
    this._config = { show_other_rooms: true, group_by_floor: false, compact: false, collapsed: false, ...config };
    this._render();
  }

  getCardSize() {
    const rooms = this._status ? this._status.rooms.length : 4;
    return 3 + Math.ceil(rooms / 2) * 2;
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._render();
    this._subscribe();
  }

  connectedCallback() {
    this._subscribe();
  }

  disconnectedCallback() {
    if (this._unsub) {
      this._unsub();
      this._unsub = null;
    }
  }

  async _subscribe() {
    if (this._unsub || this._subscribing || !this._hass || !this.isConnected) return;
    this._subscribing = true;
    try {
      const unsub = await this._hass.connection.subscribeMessage(
        (status) => {
          this._status = status;
          this._error = null;
          this._render();
        },
        { type: `${DOMAIN}/subscribe` },
      );
      if (this.isConnected) this._unsub = unsub;
      else unsub();
    } catch (err) {
      this._error = err && err.code === "not_loaded" ? "notLoaded" : (err && err.message) || String(err);
      this._render();
    } finally {
      this._subscribing = false;
    }
  }

  _onClick(event) {
    const target = event.target.closest("[data-action]");
    if (!target) return;
    const { action, id, entity } = target.dataset;
    if (action === "toggle-card") {
      this._open = !this._open;
      this._render();
    } else if (action === "toggle") {
      if (this._expanded.has(id)) this._expanded.delete(id);
      else this._expanded.add(id);
      this._render();
    } else if (action === "more-info" && entity) {
      this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: entity }, bubbles: true, composed: true }));
    } else if (action === "snooze") {
      this._hass.callService(DOMAIN, "snooze", { minutes: 60 });
    } else if (action === "acknowledge") {
      this._hass.callService(DOMAIN, "acknowledge", {});
    } else if (action === "clear") {
      this._hass.callService(DOMAIN, "clear_snooze", {});
    }
  }

  _render() {
    const lang = languageOf(this._hass);
    const t = makeTranslator(lang);
    let body;
    if (this._error) {
      body = `<div class="message">${esc(this._error === "notLoaded" ? t("notLoaded") : this._error)}</div>`;
    } else if (!this._status) {
      body = `<div class="message">…</div>`;
    } else if (!this._status.rooms.length) {
      body = `<div class="message">${esc(t("noRooms"))}</div>`;
    } else {
      body = this._renderStatus(this._status, t, lang);
    }
    const classes = [this._config.collapsed ? "slim" : "", this._config.compact ? "dense" : ""].filter(Boolean).join(" ");
    this._root.innerHTML = `<style>${STYLE}</style><ha-card class="${classes}">${body}</ha-card>`;
  }

  _renderStatus(status, t, lang) {
    const apartment = status.apartment || {};
    const inside = status.rooms.filter((room) => room.in_apartment);
    const outside = status.rooms.filter((room) => !room.in_apartment);
    const title = this._config.title || apartment.name || t("cardName");

    const parts = [];
    if (apartment.criticals) parts.push(`${apartment.criticals} ${t("critical")}`);
    if (apartment.warnings) parts.push(`${apartment.warnings} ${t("warnings")}`);
    if (apartment.sensor_issues) parts.push(`${apartment.sensor_issues} ${t("sensorProblems")}`);
    let summary;
    if (parts.length) summary = parts.join(", ");
    else if (apartment.health === "ok") summary = t("allGood");
    else summary = t("noData");

    const rooms = status.rooms.filter((room) => room.in_apartment || this._config.show_other_rooms);
    const details = [
      this._renderAlertBar(status, t, lang),
      this._renderNotes(rooms, t, lang),
      this._renderRooms(inside, t, lang),
      this._config.show_other_rooms && outside.length
        ? `<div class="section">${esc(t("otherRooms"))}</div>${this._renderGrid(outside, t, lang)}`
        : "",
    ].join("");

    const collapsed = this._config.collapsed;
    const head = `<div class="head"${collapsed ? ' data-action="toggle-card"' : ""}>
      ${ring(apartment.score, apartment.health)}
      <div class="head-text"><div class="title">${esc(title)}</div>
      <div class="summary">${esc(summary)} · ${inside.length} ${esc(t("rooms"))}</div></div>
      ${collapsed ? `<ha-icon class="chevron" icon="${this._open ? "mdi:chevron-up" : "mdi:chevron-down"}"></ha-icon>` : ""}
    </div>`;
    if (!collapsed) return head + details;
    return head + (this._open ? `<div class="body">${details}</div>` : "");
  }

  _renderAlertBar(status, t, lang) {
    const alerts = status.alerts || {};
    const snoozedUntil = alerts.snoozed && alerts.snoozed["*"];
    const parts = [];
    if (!alerts.enabled) {
      parts.push(`<ha-icon icon="mdi:bell-off-outline"></ha-icon><span>${esc(t("alertsOff"))}</span>`);
    } else if (snoozedUntil) {
      const time = new Date(snoozedUntil * 1000).toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit" });
      parts.push(`<ha-icon icon="mdi:bell-sleep-outline"></ha-icon><span>${esc(t("snoozedUntil", { time }))}</span>
        <button data-action="clear">${esc(t("clearSnooze"))}</button>`);
    } else {
      if (alerts.quiet) parts.push(`<ha-icon icon="mdi:weather-night"></ha-icon><span>${esc(t("quietNow"))}</span>`);
      const active = (alerts.episodes || []).some((e) => e.notified && !e.acknowledged);
      if (active) parts.push(`<button data-action="acknowledge">${esc(t("acknowledge"))}</button>`);
      parts.push(`<button data-action="snooze">${esc(t("snooze"))}</button>`);
    }
    return `<div class="alerts">${parts.join("")}</div>`;
  }

  _renderNotes(rooms, t, lang) {
    const notes = [];
    for (const room of rooms) {
      for (const issue of room.issues) {
        const entry = room.metrics[issue.metric];
        const text = `${room.name} · ${t(`metric_${issue.metric}`)} ${formatValue(entry, lang)} – ${t(issue.direction || "high")}`;
        notes.push({ order: LEVEL_ORDER[issue.level], color: LEVEL_COLOR[issue.level], icon: METRIC_ICONS[issue.metric], text, entity: entry.entity_id });
      }
      for (const issue of room.sensor_issues) {
        const text = `${room.name} · ${t(`metric_${issue.metric}`)}: ${t(`sensor_${issue.reason}`)}`;
        notes.push({ order: 1.5, color: LEVEL_COLOR.unknown, icon: SENSOR_ICONS[issue.reason], text, entity: issue.entity_id });
      }
    }
    if (!notes.length) return "";
    notes.sort((a, b) => a.order - b.order);
    return `<div class="notes">${notes
      .map(
        (n) => `<div class="note" style="--c:${n.color}" data-action="more-info" data-entity="${esc(n.entity)}">
          <ha-icon icon="${n.icon}"></ha-icon><span>${esc(n.text)}</span></div>`,
      )
      .join("")}</div>`;
  }

  _renderRooms(rooms, t, lang) {
    if (!this._config.group_by_floor) return this._renderGrid(rooms, t, lang);
    const floors = new Map();
    for (const room of rooms) {
      const key = room.floor || "";
      if (!floors.has(key)) floors.set(key, []);
      floors.get(key).push(room);
    }
    return [...floors.entries()]
      .map(([floor, members]) => `${floor ? `<div class="section">${esc(floor)}</div>` : ""}${this._renderGrid(members, t, lang)}`)
      .join("");
  }

  _renderGrid(rooms, t, lang) {
    return `<div class="grid">${rooms.map((room) => this._renderTile(room, t, lang)).join("")}</div>`;
  }

  _renderTile(room, t, lang) {
    const open = this._expanded.has(room.id);
    const metrics = Object.entries(room.metrics);
    const chips = metrics
      .map(([metric, entry]) => {
        const level = shownLevel(entry);
        const problem = entry.sensor !== "ok";
        const icon = problem ? SENSOR_ICONS[entry.sensor] : METRIC_ICONS[metric];
        return `<span class="chip${problem ? " sensor" : ""}" style="--c:${LEVEL_COLOR[level]}" data-action="more-info"
          data-entity="${esc(entry.entity_id)}" title="${esc(t(`metric_${metric}`))}">
          <ha-icon icon="${icon}"></ha-icon>${esc(formatValue(entry, lang))}</span>`;
      })
      .join("");
    const details = metrics
      .map(([metric, entry]) => {
        const level = shownLevel(entry);
        const state = entry.sensor !== "ok" ? t(`sensor_${entry.sensor}`) : t(`level_${entry.level}`);
        const direction = entry.sensor === "ok" && entry.direction ? ` (${t(entry.direction)})` : "";
        return `<div class="row" style="--c:${LEVEL_COLOR[level]}" data-action="more-info" data-entity="${esc(entry.entity_id)}">
          <span>${esc(t(`metric_${metric}`))}</span><span class="val">${esc(formatValue(entry, lang))}</span>
          <span class="meta">${esc(state + direction)} · ${esc(t("goodRange"))}: ${esc(goodRange(entry, lang))}</span></div>`;
      })
      .join("");
    return `<div class="tile" style="--c:${LEVEL_COLOR[room.health] || LEVEL_COLOR.unknown}">
      <div class="tile-head" data-action="toggle" data-id="${esc(room.id)}">
        <ha-icon icon="${ROOM_ICONS[room.type] || ROOM_ICONS.other}"></ha-icon>
        <div class="tile-name"><b>${esc(room.name)}</b><small>${esc(t(`level_${room.health}`))}</small></div>
        <span class="score">${room.score == null ? "–" : room.score}</span>
      </div>
      ${this._config.compact && !open ? "" : `<div class="chips">${chips}</div>`}
      ${open ? `<div class="details">${details}</div>` : ""}
    </div>`;
  }
}

class RoomFlowHealthCardEditor extends HTMLElement {
  setConfig(config) {
    this._config = config;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    if (this._form) this._form.hass = hass;
  }

  _render() {
    const t = makeTranslator(languageOf(this._hass));
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.addEventListener("value-changed", (event) => {
        this._config = event.detail.value;
        this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: this._config }, bubbles: true, composed: true }));
      });
      this.appendChild(this._form);
    }
    this._form.hass = this._hass;
    this._form.data = { show_other_rooms: true, group_by_floor: false, compact: false, collapsed: false, ...this._config };
    this._form.schema = [
      { name: "title", selector: { text: {} } },
      { name: "show_other_rooms", selector: { boolean: {} } },
      { name: "group_by_floor", selector: { boolean: {} } },
      { name: "compact", selector: { boolean: {} } },
      { name: "collapsed", selector: { boolean: {} } },
    ];
    this._form.computeLabel = (schema) => t(schema.name);
  }
}

if (!customElements.get("roomflow-health-card")) {
  customElements.define("roomflow-health-card", RoomFlowHealthCard);
  customElements.define("roomflow-health-card-editor", RoomFlowHealthCardEditor);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "roomflow-health-card",
    name: STRINGS.en.cardName,
    description: STRINGS.en.cardDescription,
    preview: false,
  });
}
