import {faceplate, faceplateStyles, models} from "./faceplate.js";

const integration = "unifi_etherlighting";
const types = {hd: "unifi-etherlighting-pro-hd-24", max: "unifi-etherlighting-pro-max-24"};
const knownHdModels = new Set(["USWED72", "USW-PRO-HD-24-POE"]);
const knownMaxModels = new Set(["USW-PRO-MAX-24-POE", "USPM24P"]);
const hexColor = /^[0-9a-f]{6}$/i;
const labels = {
  en: {
    name: "Name (optional)", entity: "Etherlighting brightness entity", demo: "Preview",
    breathing_period: "Breathing cycle (seconds)", wrongModel: "Select the card for this switch model",
    preview: "Example port activity. Select a switch to show its actual state.",
    unavailable: "Switch unavailable", missing: "Port data unavailable",
    off: "Etherlighting off", partial: "Some port states are unavailable",
    brightness: "Brightness", mode: "Color by", breathing: "Breathing",
    network: "VLAN", speed: "Link speed", breath: "On", steady: "Off",
    choose: "Select a port for details", up: "Link up", down: "Link down",
    unknown: "Link state unavailable", noColor: "Color unavailable",
    zoom: "Zoom ports", unzoom: "Fit switch",
    rack: "Switch front", port: "Port", ports: "ports linked",
  },
  de: {
    name: "Name (optional)", entity: "Etherlighting-Helligkeitsentität", demo: "Vorschau",
    breathing_period: "Breathing-Zyklus (Sekunden)", wrongModel: "Wähle die Karte für dieses Switchmodell",
    preview: "Beispielbelegung. Wähle einen Switch für den tatsächlichen Zustand.",
    unavailable: "Switch nicht verfügbar", missing: "Keine Portdaten verfügbar",
    off: "Etherlighting aus", partial: "Einige Portzustände fehlen",
    brightness: "Helligkeit", mode: "Farbe nach", breathing: "Breathing",
    network: "VLAN", speed: "Linkgeschwindigkeit", breath: "An", steady: "Aus",
    choose: "Port auswählen für Details", up: "Verbunden", down: "Kein Link",
    unknown: "Linkstatus unbekannt", noColor: "Farbe nicht verfügbar",
    zoom: "Ports vergrößern", unzoom: "Ganze Front anzeigen",
    rack: "Switchfront", port: "Port", ports: "Ports verbunden",
  },
};

const styles = `
  :host { display: block; min-width: 0; }
  *, *::before, *::after { box-sizing: border-box; }
  [hidden] { display: none !important; }
  ha-card { display: block; border-radius: var(--ha-card-border-radius, 12px); color: var(--primary-text-color, #edf1f6); background: var(--ha-card-background, #17202b); }
  header { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; padding: 18px 18px 13px; }
  h2 { margin: 0; font: 600 19px/1.22 var(--ha-font-family-body, system-ui, sans-serif); letter-spacing: -.025em; overflow-wrap: anywhere; }
  .model { color: var(--secondary-text-color, #a6b1bf); font-size: 12px; margin: 4px 0 0; }
  .status {
    display: inline-flex; align-items: center; gap: 6px; flex: 0 0 auto;
    color: var(--secondary-text-color, #a6b1bf); font-size: 12px; line-height: 23px;
  }
  .status::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
  .status[data-live]::before { background: var(--success-color, #4bca91); }
  .scroll {
    margin: 0 12px; padding: 13px 12px 17px; overflow-x: auto; scrollbar-width: thin;
    overscroll-behavior-x: contain; border-radius: 9px;
    background: linear-gradient(180deg, #101419, #242831 80%, #1a1e25);
  }
  .notice, .detail { font-size: 12px; line-height: 1.45; color: var(--secondary-text-color, #a6b1bf); }
  .notice { margin: 10px 18px 0; }
  .port-tools { display: flex; align-items: center; flex-wrap: wrap; gap: 0 12px; min-height: 34px; }
  .zoom { margin: 0 0 0 18px; min-height: 44px; padding: 0; border: 0; background: none; color: inherit; font: inherit; font-size: 12px; text-decoration: underline; text-underline-offset: 3px; cursor: pointer; }
  .detail {
    padding: 8px 18px; margin: 0;
    overflow-wrap: anywhere;
  }
  .controls { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); border-top: 1px solid var(--divider-color, #68728643); }
  .control {
    border: 0; padding: 9px 12px 10px 18px; background: none; color: inherit;
    text-align: left; font: inherit; min-height: 52px; cursor: pointer;
  }
  .control + .control { border-inline-start: 1px solid var(--divider-color, #68728643); }
  .control:disabled { cursor: default; }
  .control:enabled:hover { background: var(--secondary-background-color, #263241); }
  .control:last-child { border-end-end-radius: var(--ha-card-border-radius, 12px); }
  .control:first-child { border-end-start-radius: var(--ha-card-border-radius, 12px); }
  .control:focus-visible, .scroll:focus-visible, .zoom:focus-visible { outline: 2px solid var(--primary-color, #60a9fd); outline-offset: -2px; }
  .control span { display: block; font-size: 11px; color: var(--secondary-text-color, #a6b1bf); }
  .control strong { display: block; margin-top: 2px; font-size: 13px; font-weight: 600; overflow-wrap: anywhere; }
  ${faceplateStyles}
`;

function demoPorts(model) {
  const palette = ["55D5FF", "7C93FF", "F9CF76", "64F8B8", "EE8DF4"];
  return Array.from({length: model === "hd" ? 28 : 26}, (_, i) => ({
    number: i + 1,
    up: ![3, 6, 10, 13, 16, 17, 19, 22, 27].includes(i),
    speed: i >= 24 ? 10000 : (i % 3 === 0 ? 2500 : 1000),
    network: ["LAN", "Studio", "IoT", "AV", "Guest"][Math.floor(i / 4) % 5],
    color: palette[Math.floor(i / 4) % palette.length],
  }));
}

class EtherlightingSwitchCard extends HTMLElement {
  static getConfigForm() {
    return {
      schema: [
        {name: "entity", required: true, selector: {entity: {filter: [{integration, domain: "number"}]}}},
        {name: "name", selector: {text: {}}},
        {name: "breathing_period", default: 3, selector: {number: {min: 1, max: 12, step: .1, mode: "box", unit_of_measurement: "s"}}},
      ],
      computeLabel: (field) => labels.en[field.name],
    };
  }

  static getStubConfig(hass) {
    const modelKeys = this.model === "hd" ? knownHdModels : knownMaxModels;
    const entity = Object.entries(hass?.states || {}).find(([id, state]) =>
      id.startsWith("number.") && modelKeys.has(state.attributes?.etherlighting_display?.model)
    );
    return entity ? {entity: entity[0]} : {};
  }

  constructor() {
    super();
    this.attachShadow({mode: "open"});
    this.shadowRoot.innerHTML = `<style>${styles}</style>
      <ha-card>
        <header>
          <div><h2></h2><p class="model"></p></div>
          <span class="status"></span>
        </header>
        <div class="scroll" id="switch-front" tabindex="-1" role="region">${faceplate(this.constructor.model)}</div>
        <p class="notice" hidden></p>
        <div class="port-tools">
          <button class="zoom" type="button" aria-controls="switch-front" aria-expanded="false" hidden></button>
          <p class="detail" aria-live="polite"></p>
        </div>
        <div class="controls">
          <button type="button" class="control" data-control="brightness"><span></span><strong></strong></button>
          <button type="button" class="control" data-control="mode"><span></span><strong></strong></button>
          <button type="button" class="control" data-control="breathing"><span></span><strong></strong></button>
        </div>
      </ha-card>`;
    const root = this.shadowRoot;
    this.rack = root.querySelector(".rack");
    this.scroll = root.querySelector(".scroll");
    this.zoom = root.querySelector(".zoom");
    this.zoom.addEventListener("click", () => {
      this.zoomed = !this.zoomed;
      this.updateZoom();
    });
    this.resizeObserver = new ResizeObserver(([entry]) => {
      this.compact = entry.contentRect.width < 665;
      this.updateZoom();
    });
    this.demoData = demoPorts(this.constructor.model);
    this.jacks = [...root.querySelectorAll(".jack")];
    this.controls = [...root.querySelectorAll(".control")];
    this.scroll.addEventListener("click", (event) => {
      const port = event.target.closest(".jack");
      if (port) {
        const number = Number(port.dataset.port);
        this.selected = this.selected === number ? null : number;
        this.updateSelection();
      }
    });
    for (const control of this.controls) {
      control.addEventListener("click", () => {
        this.dispatchEvent(new CustomEvent("hass-more-info", {
          detail: {entityId: control.dataset.entity}, bubbles: true, composed: true,
        }));
      });
    }
  }

  connectedCallback() {
    this.resizeObserver.observe(this.scroll);
  }

  disconnectedCallback() {
    this.resizeObserver.disconnect();
  }

  setConfig(config) {
    if (config.entity && (typeof config.entity !== "string" || !config.entity.startsWith("number."))) {
      throw new Error("Select a UniFi Etherlighting brightness entity.");
    }
    const period = config.breathing_period ?? 3;
    if (typeof period !== "number" || !Number.isFinite(period) || period < 1 || period > 12) {
      throw new Error("Breathing cycle must be between 1 and 12 seconds.");
    }
    this.rack.style.setProperty("--breath-period", `${period}s`);
    this.config = config;
    this.rendered = null;
    this.selected = null;
    this.update();
  }

  set hass(hass) {
    this.home = hass;
    this.update();
  }

  getCardSize() {
    return 4;
  }

  getGridOptions() {
    return {columns: 12, min_columns: 6, rows: "auto"};
  }

  update() {
    if (!this.config) return;
    const id = this.config.entity;
    const demo = !id;
    const states = this.home?.states;
    const entity = states?.[id];
    const registry = this.home?.entities;
    const deviceId = registry?.[id]?.device_id;
    const device = this.home?.devices?.[deviceId];
    const language = this.home?.locale?.language || this.home?.language || "en";
    if (registry !== this.registry || deviceId !== this.deviceId) {
      this.registry = registry;
      this.deviceId = deviceId;
      this.related = deviceId ? Object.keys(registry).filter((id) => {
        const item = registry[id];
        return item.device_id === deviceId && item.platform === integration;
      }) : [];
    }
    const modeId = this.related?.find((id) => id.startsWith("select.") && states?.[id]);
    const breathingId = this.related?.find((id) => id.startsWith("switch.") && states?.[id]);
    const snapshot = [entity, device, language, modeId, states?.[modeId], breathingId, states?.[breathingId]];
    if (this.rendered?.every((value, index) => value === snapshot[index])) return;
    this.rendered = snapshot;
    this.text = labels[language.split("-")[0]] || labels.en;
    const controlIds = {brightness: id, mode: modeId, breathing: breathingId};
    const model = models[this.constructor.model];
    const display = entity?.attributes?.etherlighting_display;
    const expectedOtherModels = this.constructor.model === "hd" ? knownMaxModels : knownHdModels;
    const wrongModel = expectedOtherModels.has(display?.model);
    const brightness = demo ? 76 : Number(entity?.state);
    const online = !demo && !wrongModel && Number.isFinite(brightness) && brightness >= 0 && brightness <= 100;
    const mode = demo ? "network" : display?.mode;
    const behavior = demo ? "breath" : display?.behavior;
    const enabled = demo || display?.enabled === true;
    const portData = demo ? this.demoData : online && Array.isArray(display?.ports) ? display.ports : [];
    this.ports = new Map(portData.map((port) => [port.number, port]));
    this.rack.toggleAttribute("data-breathing", (online || demo) && enabled && brightness > 0 && behavior === "breath");
    const intensity = Math.pow(brightness / 100, .7);
    let linked = 0;
    let known = 0;
    for (const jack of this.jacks) {
      const port = this.ports.get(Number(jack.dataset.port));
      if (typeof port?.up === "boolean") known += 1;
      if (port?.up === true) linked += 1;
      const lit = enabled && brightness > 0 && port?.up === true && hexColor.test(port.color || "") && port.color !== "000000";
      jack.toggleAttribute("data-lit", lit);
      jack.style.setProperty("--color", lit ? `#${port.color}` : "white");
      jack.style.setProperty("--intensity", lit ? intensity : 0);
    }

    const root = this.shadowRoot;
    const title = this.config.name || device?.name_by_user || device?.name || model.name;
    root.querySelector("h2").textContent = title;
    const modelLine = root.querySelector(".model");
    modelLine.textContent = model.name;
    modelLine.hidden = title === model.name;
    this.scroll.setAttribute("aria-label", this.text.rack);
    this.updateZoom();
    const status = root.querySelector(".status");
    const statusMessage = demo ? this.text.demo
      : online && known ? `${linked} ${this.text.ports}` : "";
    status.textContent = statusMessage;
    status.hidden = !statusMessage;
    status.toggleAttribute("data-live", online && known > 0);
    const notice = root.querySelector(".notice");
    const message = demo ? this.text.preview
      : wrongModel ? this.text.wrongModel
      : !online ? this.text.unavailable
      : !known ? this.text.missing
      : !enabled ? this.text.off
      : known < this.jacks.length ? this.text.partial : "";
    notice.textContent = message;
    notice.hidden = !message;
    this.updateSelection();

    for (const control of this.controls) {
      const key = control.dataset.control;
      const target = controlIds[key];
      const targetState = states?.[target];
      const readiness = key === "breathing" ? "behavior_write_ready" : `${key}_write_ready`;
      control.dataset.entity = target || "";
      control.disabled = !online || !targetState?.state ||
        ["unknown", "unavailable"].includes(targetState.state) ||
        targetState.attributes?.[readiness] === false;
      control.querySelector("span").textContent = this.text[key];
      control.querySelector("strong").textContent = {
        brightness: demo || online ? `${brightness}%` : "—",
        mode: demo || online ? this.text[mode] || "—" : "—",
        breathing: demo || online ? this.text[behavior] || "—" : "—",
      }[key];
    }
  }

  updateZoom() {
    const expanded = Boolean(this.compact && this.zoomed);
    const overview = Boolean(this.compact && !expanded);
    this.rack.toggleAttribute("data-zoomed", expanded);
    this.rack.toggleAttribute("data-overview", overview);
    this.scroll.tabIndex = expanded ? 0 : -1;
    if (!expanded) this.scroll.scrollLeft = 0;
    this.zoom.hidden = !this.compact;
    this.zoom.setAttribute("aria-expanded", String(expanded));
    if (this.text) this.zoom.textContent = expanded ? this.text.unzoom : this.text.zoom;
    if (overview && this.jacks.includes(this.shadowRoot.activeElement)) this.zoom.focus();
    for (const jack of this.jacks) {
      jack.tabIndex = overview ? -1 : 0;
      if (overview) jack.setAttribute("aria-hidden", "true");
      else jack.removeAttribute("aria-hidden");
    }
    this.shadowRoot.querySelector(".detail").hidden = overview;
  }

  portLabel(number) {
    const port = this.ports.get(number);
    const name = `${this.text.port} ${number}`;
    if (port?.up === false) return `${name} · ${this.text.down}`;
    if (port?.up !== true) return `${name} · ${this.text.unknown}`;
    const speed = port.speed >= 1000 ? `${port.speed / 1000} Gb/s` : port.speed ? `${port.speed} Mb/s` : null;
    return [name, this.text.up, speed, port.network, port.color ? null : this.text.noColor].filter(Boolean).join(" · ");
  }

  updateSelection() {
    for (const jack of this.jacks) {
      const number = Number(jack.dataset.port);
      const name = this.portLabel(number);
      jack.setAttribute("aria-label", name);
      jack.setAttribute("aria-pressed", String(number === this.selected));
      jack.title = name;
    }
    this.shadowRoot.querySelector(".detail").textContent =
      this.selected ? this.portLabel(this.selected) : this.text.choose;
  }
}

window.customCards ||= [];
for (const [model, type] of Object.entries(types)) {
  if (customElements.get(type)) continue;
  customElements.define(type, class extends EtherlightingSwitchCard {
    static model = model;
  });
  window.customCards.push({
    type,
    name: `UniFi ${models[model].name}`,
    description: "Switch front with live Etherlighting and port status",
    preview: true,
    documentationURL: "https://github.com/TimMixedIt/unifi-etherlighting#dashboard-cards",
  });
}
