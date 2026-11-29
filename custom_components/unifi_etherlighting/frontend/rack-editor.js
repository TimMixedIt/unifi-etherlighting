import {rackCatalog, rackConfig, rackSiteLabels, rackText, switchReference} from "./rack-config.js";
import {rackModelName} from "./rack-models.js";

const styles = `
  :host { display: block; }
  *, *::before, *::after { box-sizing: border-box; }
  [hidden] { display: none !important; }
  .select-row { display: flex; flex-wrap: wrap; align-items: end; gap: 8px; }
  label { display: grid; gap: 4px; min-width: 0; font-size: 13px; }
  .select-row label { flex: 1 1 160px; }
  select, button, input { min-height: 42px; max-width: 100%; color: inherit; font: inherit; }
  select, button { border: 1px solid var(--divider-color); border-radius: 5px;
    background: var(--card-background-color); padding: 4px 8px; }
  button:enabled { cursor: pointer; }
  button:disabled { opacity: .5; }
  ol { list-style: none; margin: 12px 0; padding: 0; }
  li { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 4px 10px;
    border: 1px solid var(--divider-color); border-radius: 6px; padding: 4px 6px; margin-bottom: 5px; min-width: 0; }
  li[data-drop] { outline: 2px solid var(--primary-color); }
  .drag-handle { align-self: stretch; display: grid; place-items: center; width: 22px; cursor: grab;
    color: var(--secondary-text-color); font-size: 16px; user-select: none; }
  .drag-handle:active { cursor: grabbing; }
  .device-text { flex: 1 1 145px; min-width: 0; overflow-wrap: anywhere; }
  .model, .empty { color: var(--secondary-text-color); font-size: 12px; }
  .model { display: block; }
  .order-buttons { display: flex; flex-wrap: wrap; gap: 4px; }
  .order-buttons button { min-width: 42px; }
  .design { display: flex; flex-wrap: wrap; border-top: 1px solid var(--divider-color); padding-top: 12px;
    gap: 10px 14px; }
  .color-row { display: flex; align-items: end; gap: 5px; }
  input[type=color] { padding: 1px; width: 46px; background: transparent; }
`;

class EtherlightingRackEditor extends HTMLElement {
  constructor() {
    super();
    const root = this.attachShadow({mode: "open"});
    root.innerHTML = `<style>${styles}</style>
      <div class="select-row">
        <label><span class="select-label"></span><select class="switch-picker"></select></label>
        <button type="button" class="add"></button>
      </div>
      <p class="empty" hidden></p><ol></ol>
      <div class="design">
        <div class="color-row" data-setting="background">
          <label><span></span><input type="color"></label><button type="button"></button>
        </div>
        <div class="color-row" data-setting="label_color">
          <label><span></span><input type="color"></label><button type="button"></button>
        </div>
      </div>`;
    this.picker = root.querySelector("select");
    this.add = root.querySelector(".add");
    this.order = root.querySelector("ol");
    this.picker.addEventListener("change", () => this.updateAdd());
    this.add.addEventListener("click", () => {
      const record = rackCatalog(this.home).get(this.picker.value);
      if (record && !this.config.switches.some(({id}) => id === record.device.id)) {
        this.publish({...this.config, switches: [...this.config.switches, switchReference(record.device)]});
      }
    });
    this.design = [...root.querySelectorAll(".color-row")];
    for (const row of this.design) {
      const key = row.dataset.setting;
      row.querySelector("input").addEventListener("change", (event) => {
        this.publish({...this.config, [key]: event.target.value});
      });
      row.querySelector("button").addEventListener("click", () => {
        const next = {...this.config};
        delete next[key];
        this.publish(next);
      });
    }
  }

  setConfig(config) {
    this.config = rackConfig(config);
    this.render();
  }

  set hass(hass) {
    this.home = hass;
    this.render();
  }

  publish(config) {
    this.setConfig(config);
    this.dispatchEvent(new CustomEvent("config-changed", {
      detail: {config}, bubbles: true, composed: true,
    }));
  }

  updateAdd() {
    this.add.disabled = !this.picker.value;
  }

  render() {
    if (!this.config) return;
    const root = this.shadowRoot;
    const text = rackText(this.home);
    const catalog = rackCatalog(this.home);
    const selected = new Set(this.config.switches.map(({id}) => id));
    const available = [...catalog.values()].filter(({device}) => !selected.has(device.id));

    root.querySelector(".select-label").textContent = text.chooseSwitch;
    this.add.textContent = text.add;
    const empty = root.querySelector(".empty");
    empty.textContent = text.noDevices;
    empty.hidden = catalog.size > 0;
    const siteLabels = rackSiteLabels(this.home, catalog);
    const options = available.map(({device, entity}) => {
      const model = rackModelName(device.model);
      const info = [device.name, model !== device.name && model, siteLabels.get(entity)].filter(Boolean);
      return [device.id, info.join(" · ")];
    });
    const pickerSignature = JSON.stringify([text.chooseSwitch, options]);
    if (this.pickerSignature !== pickerSignature) {
      const previous = this.picker.value;
      this.picker.replaceChildren(new Option(text.chooseSwitch, ""),
        ...options.map(([id, label]) => new Option(label, id)));
      if (options.some(([id]) => id === previous)) this.picker.value = previous;
      this.pickerSignature = pickerSignature;
    }
    this.picker.disabled = !options.length;
    this.updateAdd();

    const order = this.config.switches.map((reference) => {
      const record = catalog.get(reference.id);
      const device = record?.device;
      return {id: reference.id, name: device?.name || reference.name || text.offline,
        model: rackModelName(device?.model || reference.model), available: Boolean(record?.available && device?.available)};
    });
    this.order.setAttribute("aria-label", text.order);
    const orderSignature = JSON.stringify([text.order, order]);
    if (this.orderSignature !== orderSignature) {
      this.order.replaceChildren(...order.map((item, index) => this.makeRow(item, index, order.length, text)));
      this.orderSignature = orderSignature;
    }

    for (const row of this.design) {
      const key = row.dataset.setting;
      row.querySelector("span").textContent = key === "background" ? text.background : text.label;
      const input = row.querySelector("input");
      if (root.activeElement !== input) input.value = this.config[key] || (key === "background" ? "#202429" : "#eeeeee");
      const reset = row.querySelector("button");
      reset.textContent = text.theme;
      reset.disabled = !this.config[key];
    }
  }

  makeRow(item, index, count, text) {
    const row = document.createElement("li");
    row.dataset.switch = item.id;
    const handle = document.createElement("span");
    handle.className = "drag-handle";
    handle.draggable = true;
    handle.setAttribute("aria-hidden", "true");
    handle.title = text.drag;
    handle.textContent = "⠿";
    row.append(handle);
    const description = document.createElement("div");
    description.className = "device-text";
    description.textContent = item.name;
    const model = document.createElement("span");
    model.className = "model";
    model.textContent = [item.model !== item.name && item.model, !item.available && text.missing]
      .filter(Boolean).join(" · ");
    description.append(model);
    row.append(description);

    const buttons = document.createElement("div");
    buttons.className = "order-buttons";
    for (const [action, label, symbol] of [
      ["up", text.upOrder, "↑"], ["down", text.downOrder, "↓"], ["remove", text.remove, "×"],
    ]) {
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.action = action;
      button.textContent = symbol;
      button.title = label;
      button.setAttribute("aria-label", `${label} · ${item.name}`);
      button.disabled = (action === "up" && index === 0) || (action === "down" && index === count - 1);
      button.addEventListener("click", () => {
        if (action === "remove") {
          this.publish({...this.config, switches: this.config.switches.filter(({id}) => id !== item.id)});
          this.picker.focus();
        } else {
          this.move(item.id, index + (action === "up" ? -1 : 1), action);
        }
      });
      buttons.append(button);
    }
    row.append(buttons);
    handle.addEventListener("dragstart", (event) => {
      this.dragging = item.id;
      event.dataTransfer.effectAllowed = "move";
      event.dataTransfer.setData("text/plain", item.id);
    });
    row.addEventListener("dragover", (event) => {
      if (this.dragging && this.dragging !== item.id) {
        event.preventDefault();
        event.dataTransfer.dropEffect = "move";
        row.setAttribute("data-drop", "");
      }
    });
    row.addEventListener("dragleave", (event) => {
      if (!(event.relatedTarget instanceof Node) || !row.contains(event.relatedTarget)) row.removeAttribute("data-drop");
    });
    row.addEventListener("drop", (event) => {
      event.preventDefault();
      this.move(this.dragging, index);
      this.clearDrag();
    });
    handle.addEventListener("dragend", () => this.clearDrag());
    return row;
  }

  clearDrag() {
    this.dragging = null;
    for (const row of this.order.querySelectorAll("[data-drop]")) row.removeAttribute("data-drop");
  }

  move(id, index, focusAction) {
    const switches = [...this.config.switches];
    const start = switches.findIndex((entry) => entry.id === id);
    if (start < 0 || start === index || index < 0 || index >= switches.length) return;
    const [reference] = switches.splice(start, 1);
    switches.splice(index, 0, reference);
    this.publish({...this.config, switches});
    if (focusAction) {
      const row = [...this.order.children].find((element) => element.dataset.switch === id);
      const button = row?.querySelector(`[data-action="${focusAction}"]`);
      (button && !button.disabled ? button : row?.querySelector("button:enabled"))?.focus();
    }
  }
}

if (!customElements.get("unifi-etherlighting-rack-editor")) {
  customElements.define("unifi-etherlighting-rack-editor", EtherlightingRackEditor);
}
