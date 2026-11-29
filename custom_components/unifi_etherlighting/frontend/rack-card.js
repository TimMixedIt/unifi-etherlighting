import {rackCatalog, rackConfig, rackSiteLabels, rackText, switchReference} from "./rack-config.js";
import {rackFaceplate, rackFaceplateStyles} from "./rack-models.js";
import {describePort, moreInfo, paintPorts} from "./port-view.js";

const type = "unifi-etherlighting-rack";
const deviceControls = [
  ["brightness", "brightness_write_ready"],
  ["mode", "mode_write_ready"],
  ["breathing", "behavior_write_ready"],
];
const unknownStates = ["unknown", "unavailable"];
const portMedia = {rj45: "RJ45", sfpplus: "SFP+", sfp28: "SFP28"};

const rowStyles = `
  :host { display: block; min-width: 0; }
  *, *::before, *::after { box-sizing: border-box; }
  [hidden] { display: none !important; }
  header { display: flex; justify-content: space-between; align-items: baseline; gap: 8px 18px;
    flex-wrap: wrap; padding: 0 2px 9px; }
  h3 { margin: 0; font-size: 14px; overflow-wrap: anywhere; }
  .model, .status, .notice, .detail { color: var(--rack-label, var(--secondary-text-color)); font-size: 12px; }
  .model { margin-inline-start: 6px; }
  .status { white-space: nowrap; }
  .status::before { display: inline-block; content: ""; width: 6px; height: 6px; border-radius: 50%;
    margin-inline-end: 5px; background: currentColor; vertical-align: 2px; }
  .status[data-live]::before { background: var(--success-color, #339875); }
  .scroll { padding: 9px 8px 13px; background: linear-gradient(#15181c, #252a30);
    overflow: auto hidden; overscroll-behavior-inline: contain; border-radius: 7px; scrollbar-width: thin; }
  .notice { margin: 7px 2px 0; }
  .detail { margin: 0; overflow-wrap: anywhere; }
  .tools { display: flex; flex-wrap: wrap; align-items: center; gap: 2px 12px; padding: 2px; }
  .tools:has(.detail[hidden]):has(.zoom[hidden]) { display: none; }
  .controls { margin-top: 6px; }
  button { font: inherit; }
  .zoom { border: 0; padding: 0; min-height: 44px; background: transparent;
    color: inherit; cursor: pointer; text-decoration: underline; text-underline-offset: 3px; font-size: 12px; }
  .controls { display: flex; gap: 6px; flex-wrap: wrap; padding: 0 2px; }
  .control { text-align: start; background: transparent; color: inherit;
    border: 1px solid var(--divider-color); border-radius: 6px; min-height: 33px;
    font-size: 12px; padding: 5px 8px; cursor: pointer; }
  .control:disabled { cursor: default; border-color: transparent; padding-inline-start: 0; }
  .control span { color: var(--rack-label, var(--secondary-text-color)); margin-inline-end: 5px; }
  .zoom:focus-visible, .control:focus-visible, .scroll:focus-visible {
    outline: 2px solid var(--primary-color); outline-offset: -2px; }
  ${rackFaceplateStyles}
`;

class RackSwitchRow extends HTMLElement {
  constructor() {
    super();
    const root = this.attachShadow({mode: "open"});
    root.innerHTML = `<style>${rowStyles}</style>
      <article>
        <header><h3><span class="name"></span> <span class="model"></span></h3><span class="status"></span></header>
        <div id="front" class="scroll" role="region" tabindex="-1"></div>
        <p class="notice" hidden></p>
        <div class="tools">
          <button class="zoom" type="button" aria-controls="front" aria-expanded="false" hidden></button>
          <p class="detail" aria-live="polite"></p>
        </div>
        <div class="controls">
          ${deviceControls.map(([key]) => `<button type="button" class="control" data-control="${key}"><span></span> <strong></strong></button>`).join("")}
        </div>
      </article>`;
    this.scroll = root.querySelector(".scroll");
    this.zoom = root.querySelector(".zoom");
    this.controls = [...root.querySelectorAll(".control")];
    this.zoom.addEventListener("click", (event) => {
      this.zoomed = !this.zoomed;
      this.updateZoom();
      if (this.zoomed && event.detail === 0) this.scroll.focus();
    });
    this.scroll.addEventListener("click", (event) => {
      const jack = event.target.closest(".jack");
      if (!jack) return;
      const number = Number(jack.dataset.port);
      this.selected = this.selected === number ? null : number;
      this.updateZoom();
      this.updateSelection();
    });
    for (const control of this.controls) {
      control.addEventListener("click", () => moreInfo(this, control.dataset.entity));
    }
    this.observer = new ResizeObserver(([entry]) => {
      const compact = entry.contentRect.width < 665;
      if (compact === this.compact) return;
      this.compact = compact;
      this.updateZoom();
    });
  }

  connectedCallback() {
    this.observer.observe(this.scroll);
  }

  disconnectedCallback() {
    this.observer.disconnect();
  }

  present(reference, record, text, states) {
    const device = record?.device;
    const online = Boolean(record?.available && device?.available);
    const model = device?.model || reference.model || "";
    const name = device?.name || reference.name || text.offline;
    const controls = device?.controls;
    const snapshot = [reference, device, name, model, online, text,
      ...deviceControls.map(([key]) => states?.[controls?.[key]])];
    if (this.previous?.every((value, index) => value === snapshot[index])) return;
    this.previous = snapshot;
    this.text = text;

    // Retain the last known schematic layout during a temporary outage.
    const ports = Array.isArray(device?.ports) && device.ports.length ? device.ports : null;
    if (model !== this.model || ports) {
      this.model = model;
      if (ports) this.layoutPorts = ports;
      else this.layoutPorts = [];
    }
    const rendering = rackFaceplate(model, this.layoutPorts || []);
    if (rendering.markup !== this.markup) {
      this.markup = rendering.markup;
      this.scroll.innerHTML = rendering.markup;
      this.rack = this.scroll.querySelector(".rack");
      this.jacks = [...this.scroll.querySelectorAll(".jack")];
      if (!this.jacks.some((jack) => Number(jack.dataset.port) === this.selected)) this.selected = null;
      this.updateZoom();
    }
    const root = this.shadowRoot;
    root.querySelector(".name").textContent = name;
    root.querySelector(".model").textContent =
      rendering.modelName && rendering.modelName !== name ? rendering.modelName : "";
    this.scroll.setAttribute("aria-label", `${text.front} · ${name}`);
    const status = root.querySelector(".status");
    const brightness = online && Number.isFinite(device.brightness) ? device.brightness : 0;
    this.ports = new Map((online && ports ? ports : []).map((port) => [port.number, port]));
    const {known, linked} = paintPorts(
      this.rack, this.jacks, this.ports, brightness, online && device.enabled === true, device?.behavior
    );
    status.textContent = online ? (known ? text.links(linked) : text.noPorts) : text.offline;
    status.toggleAttribute("data-live", online && known > 0);
    const values = {
      brightness: online && Number.isFinite(device.brightness) ? `${device.brightness}%` : "—",
      mode: online ? text[device.mode] || "—" : "—",
      breathing: online ? text[device.behavior] || "—" : "—",
    };
    for (const [index, [key, ready]] of deviceControls.entries()) {
      const button = this.controls[index];
      const target = controls?.[key];
      const targetState = states?.[target];
      button.dataset.entity = target || "";
      button.disabled = !online || !targetState?.state || unknownStates.includes(targetState.state) ||
        targetState.attributes?.[ready] !== true;
      button.querySelector("span").textContent = text[key];
      button.querySelector("strong").textContent = values[key];
    }
    const notice = root.querySelector(".notice");
    notice.textContent = [
      rendering.schematic && text.schematic,
      online && device.enabled === false && text.disabled,
      online && known > 0 && known < this.jacks.length && text.incomplete,
      online && this.controls.every((control) => control.disabled) &&
        (Object.keys(controls || {}).length ? text.readOnlyControls : text.controlHint),
    ].filter(Boolean).join(" · ");
    notice.hidden = !notice.textContent;
    this.updateZoom();
    this.updateSelection();
  }

  updateZoom() {
    if (!this.rack) return;
    const useZoom = this.compact && !this.rack.hasAttribute("data-schematic");
    const expanded = Boolean(useZoom && this.zoomed);
    const overview = Boolean(useZoom && !expanded);
    this.rack.toggleAttribute("data-zoomed", expanded);
    this.rack.toggleAttribute("data-overview", overview);
    this.scroll.tabIndex = expanded ? 0 : -1;
    if (!expanded) this.scroll.scrollLeft = 0;
    this.zoom.hidden = !useZoom || !this.jacks.length;
    this.zoom.setAttribute("aria-expanded", String(expanded));
    this.zoom.textContent = expanded ? this.text.fit : this.text.wide;
    if (overview && this.jacks.includes(this.shadowRoot.activeElement)) this.zoom.focus();
    for (const jack of this.jacks) {
      jack.tabIndex = overview ? -1 : 0;
      if (overview) jack.setAttribute("aria-hidden", "true");
      else jack.removeAttribute("aria-hidden");
    }
    this.shadowRoot.querySelector(".detail").hidden = overview || !this.selected;
  }

  updateSelection() {
    let detail = "";
    for (const jack of this.jacks) {
      const number = Number(jack.dataset.port);
      const medium = portMedia[jack.dataset.portType] || (jack.classList.contains("copper") && "RJ45") ||
        (jack.classList.contains("sfp") && "SFP+");
      const label = describePort(this.ports.get(number), number, this.text, medium);
      const selected = number === this.selected;
      jack.setAttribute("aria-label", label);
      jack.setAttribute("aria-pressed", String(selected));
      jack.title = label;
      if (selected) detail = label;
    }
    this.shadowRoot.querySelector(".detail").textContent = detail;
  }
}

const styles = `
  :host { display: block; min-width: 0; }
  *, *::before, *::after { box-sizing: border-box; }
  [hidden] { display: none !important; }
  ha-card { display: block; background: var(--rack-background, var(--ha-card-background, var(--card-background-color)));
    border-radius: var(--ha-card-border-radius, 12px); color: var(--rack-label, var(--primary-text-color)); }
  .wrapper { padding: 14px; min-width: 0; }
  h2 { margin: 0 0 14px; font-size: 18px; font-weight: 600; }
  .switches { display: grid; gap: 10px; }
  unifi-etherlighting-rack-row + unifi-etherlighting-rack-row { border-top: 1px solid var(--divider-color); padding-top: 10px; }
  .empty { margin: 0; color: var(--rack-label, var(--secondary-text-color)); }
  .palettes:not(:empty) { border-top: 1px solid var(--divider-color); margin-top: 12px; padding-top: 3px; }
  summary { cursor: pointer; padding: 9px 2px; min-height: 38px; font-weight: 600; overflow-wrap: anywhere; }
  .palette p { color: var(--rack-label, var(--secondary-text-color)); font-size: 12px; margin: 0 0 8px; }
  .fields { display: flex; flex-wrap: wrap; align-items: end; gap: 8px; }
  .fields label { display: grid; gap: 3px; font-size: 12px; }
  .target { min-width: 0; max-width: 100%; flex: 1 1 180px; }
  select, input, button { min-height: 38px; max-width: 100%; font: inherit; color: inherit; }
  select, button { border: 1px solid var(--divider-color); border-radius: 5px;
    padding: 4px 8px; background: var(--card-background-color); color: var(--primary-text-color); }
  input[type=color] { width: 48px; border: 1px solid var(--divider-color); padding: 2px; background: transparent; }
  button:enabled { cursor: pointer; }
  button:disabled, select:disabled, input:disabled { opacity: .65; }
  .palette .result { margin-top: 7px; }
  @media (max-width: 450px) { .wrapper { padding: 10px; } }
`;

function rgbHex(rgb) {
  return Array.isArray(rgb) && rgb.length === 3 &&
    rgb.every((channel) => Number.isInteger(channel) && channel >= 0 && channel <= 255)
    ? "#" + rgb.map((channel) => channel.toString(16).padStart(2, "0")).join("")
    : null;
}

class EtherlightingRack extends HTMLElement {
  static getStubConfig(hass) {
    const records = [...rackCatalog(hass).values()];
    const first = records.find((record) => record.available && record.device.available) ||
      records.find((record) => record.available);
    return {switches: first ? [switchReference(first.device)] : []};
  }

  static async getConfigElement() {
    await import("./rack-editor.js");
    return document.createElement("unifi-etherlighting-rack-editor");
  }

  constructor() {
    super();
    const root = this.attachShadow({mode: "open"});
    root.innerHTML = `<style>${styles}</style><ha-card>
      <div class="wrapper">
        <h2></h2><p class="empty" hidden></p><div class="switches"></div><div class="palettes"></div>
      </div>
    </ha-card>`;
    this.rows = new Map();
    this.palettes = new Map();
    this.rowList = root.querySelector(".switches");
    this.paletteList = root.querySelector(".palettes");
  }

  setConfig(config) {
    this.config = rackConfig(config);
    this.style.setProperty("--rack-background", this.config.background || "");
    this.style.setProperty("--rack-label", this.config.label_color || "");
    this.update();
  }

  set hass(hass) {
    this.home = hass;
    this.update();
  }

  getCardSize() {
    return Math.max(3, 2 * (this.config?.switches.length || 0) + 1);
  }

  getGridOptions() {
    return {columns: 12, min_columns: 6, rows: "auto"};
  }

  update() {
    if (!this.config) return;
    const text = rackText(this.home);
    const queried = rackCatalog(this.home);
    const activeRows = new Set();
    const sites = new Map();
    this.shadowRoot.querySelector("h2").textContent = text.title;
    const empty = this.shadowRoot.querySelector(".empty");
    empty.hidden = this.config.switches.length > 0;
    empty.textContent = queried.size ? text.configure : text.noDevices;
    this.config.switches.forEach((reference, index) => {
      const record = queried.get(reference.id);
      if (record) {
        if (!sites.has(record.entity)) sites.set(record.entity, {record, names: []});
        sites.get(record.entity).names.push(record.device.name);
      }
      let row = this.rows.get(reference.id);
      if (!row) {
        row = document.createElement("unifi-etherlighting-rack-row");
        this.rows.set(reference.id, row);
      }
      row.present(reference, record, text, this.home?.states);
      if (this.rowList.children[index] !== row) {
        this.rowList.insertBefore(row, this.rowList.children[index] || null);
      }
      activeRows.add(reference.id);
    });
    for (const [id, row] of this.rows) {
      if (!activeRows.has(id)) {
        row.remove();
        this.rows.delete(id);
      }
    }
    let index = 0;
    const siteLabels = rackSiteLabels(this.home, queried);
    for (const [id, site] of sites) {
      const panel = this.palettes.get(id) || this.addPalette(id);
      this.updatePalette(panel, site, siteLabels.get(id), text);
      if (this.paletteList.children[index] !== panel.element) {
        this.paletteList.insertBefore(panel.element, this.paletteList.children[index] || null);
      }
      index += 1;
    }
    for (const [id, panel] of this.palettes) {
      if (!sites.has(id)) {
        panel.element.remove();
        this.palettes.delete(id);
      }
    }
  }

  addPalette(id) {
    const element = document.createElement("details");
    element.className = "palette";
    element.innerHTML = `<summary></summary><p class="impact"></p><div class="fields">
      <label class="target"><span></span><select class="color-target"></select></label>
      <label class="color"><span></span><input type="color"></label>
      <button type="button" class="apply-color"></button>
    </div><p class="result" aria-live="polite" hidden></p>`;
    const panel = {
      element, target: element.querySelector("select"), input: element.querySelector("input"),
      apply: element.querySelector("button"), result: element.querySelector(".result"),
    };
    panel.target.addEventListener("change", () => {
      panel.dirty = false;
      panel.message = "";
      this.updatePaletteControls(panel);
    });
    panel.input.addEventListener("input", () => {
      panel.dirty = true;
      panel.message = "";
      this.updatePaletteControls(panel);
    });
    panel.apply.addEventListener("click", () => this.applyColor(panel));
    this.palettes.set(id, panel);
    return panel;
  }

  updatePalette(panel, {record, names}, siteLabel, text) {
    const {element, target} = panel;
    panel.scopeAvailable = record.available;
    panel.text = text;
    element.querySelector("summary").textContent =
      `${text.palette} · ${text.site} ${siteLabel}${names.length ? ` · ${names.join(", ")}` : ""}`;
    element.querySelector(".impact").textContent = text.impact;
    element.querySelector(".target span").textContent = text.target;
    element.querySelector(".color span").textContent = text.color;
    panel.apply.textContent = text.apply;
    const colors = Array.isArray(record.catalog.colors) ? record.catalog.colors : [];
    const options = colors.map((rule) => [rule.entity, `${text[rule.category]} · ${rule.name}`]);
    const signature = JSON.stringify(options);
    if (panel.signature !== signature) {
      const previous = target.value;
      target.replaceChildren(...options.map(([id, name]) => new Option(name, id)));
      if (options.some(([id]) => id === previous)) target.value = previous;
      else {
        panel.dirty = false;
        panel.message = "";
      }
      panel.signature = signature;
    }
    this.updatePaletteControls(panel);
  }

  updatePaletteControls(panel) {
    const entity = this.home?.states?.[panel.target.value];
    const color = rgbHex(entity?.attributes?.rgb_color);
    panel.writable = panel.scopeAvailable && Boolean(color && entity?.state &&
      !unknownStates.includes(entity.state) && entity.attributes.color_write_ready === true);
    if (!panel.dirty) panel.input.value = color || "#000000";
    panel.target.disabled = panel.pending || !panel.target.options.length;
    panel.input.disabled = panel.pending || !panel.writable;
    panel.apply.disabled = panel.pending || !panel.writable || !panel.dirty || panel.input.value === color;
    const message = !panel.writable && !panel.pending ? panel.text.readOnly : panel.message || "";
    panel.result.textContent = message;
    panel.result.hidden = !message;
  }

  async applyColor(panel) {
    if (panel.apply.disabled || !this.home?.callService) return;
    const entityId = panel.target.value;
    const color = panel.input.value.slice(1);
    const rgb = [0, 2, 4].map((offset) => Number.parseInt(color.slice(offset, offset + 2), 16));
    panel.pending = true;
    panel.message = panel.text.sending;
    this.updatePaletteControls(panel);
    try {
      await this.home.callService("light", "turn_on", {rgb_color: rgb}, {entity_id: entityId});
      if (panel.target.value === entityId) {
        panel.dirty = false;
        panel.message = panel.text.sent;
      }
    } catch {
      if (panel.target.value === entityId) panel.message = panel.text.failed;
    } finally {
      panel.pending = false;
      this.updatePaletteControls(panel);
    }
  }
}

if (!customElements.get(type)) {
  customElements.define("unifi-etherlighting-rack-row", RackSwitchRow);
  customElements.define(type, EtherlightingRack);
  window.customCards ||= [];
  window.customCards.push({
    type, name: "UniFi Etherlighting Rack",
    description: "Arrange and control your Etherlighting switches",
    preview: true,
  });
}
