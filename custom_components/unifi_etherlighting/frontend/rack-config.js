const locale = {
  en: {
    title: "UniFi Etherlighting Rack", description: "Arrange and control your Etherlighting switches",
    chooseSwitch: "Select switch", add: "Add", noDevices: "No compatible switches have been discovered.",
    configure: "Select one or more switches in the card editor.", offline: "Switch unavailable",
    noPorts: "Port data unavailable", incomplete: "Some port states are unavailable", disabled: "Etherlighting off",
    links: (count) => `${count} ${count === 1 ? "port" : "ports"} linked`,
    schematic: "Schematic port view", wide: "Zoom ports", fit: "Fit switch",
    inspect: "Select a port for details", background: "Background", label: "Label color",
    theme: "Use theme", missing: "Currently unavailable", order: "Switch order",
    remove: "Remove", drag: "Drag to reorder", upOrder: "Move up", downOrder: "Move down",
    port: "Port", up: "Link up", down: "Link down", unknown: "Link state unavailable",
    controlHint: "Enable this switch in the integration to adjust its brightness or mode.",
    readOnlyControls: "Switch settings are currently read-only.",
    noColor: "Color unavailable", brightness: "Brightness", mode: "Color by", breathing: "Breathing",
    network: "VLAN", speed: "Link speed", breath: "On", steady: "Off", front: "Switch front",
    palette: "LED colors", site: "Site", target: "Color rule", color: "LED color", apply: "Apply color",
    impact: "Other switches in this UniFi site can also use these color rules.",
    readOnly: "Color changes are currently unavailable.",
    sending: "Applying color…", sent: "Change accepted by Home Assistant.",
    failed: "The color change failed. Check the switch and try again.",
  },
  de: {
    title: "UniFi Etherlighting Rack", description: "Etherlighting-Switches anordnen und steuern",
    chooseSwitch: "Switch auswählen", add: "Hinzufügen", noDevices: "Keine kompatiblen Switches gefunden.",
    configure: "Wähle im Karteneditor einen oder mehrere Switches aus.", offline: "Switch nicht verfügbar",
    noPorts: "Keine Portdaten verfügbar", incomplete: "Einige Portzustände fehlen", disabled: "Etherlighting aus",
    links: (count) => `${count} ${count === 1 ? "Port" : "Ports"} verbunden`,
    schematic: "Schematische Portansicht", wide: "Ports vergrößern", fit: "Ganze Front anzeigen",
    inspect: "Port auswählen für Details", background: "Hintergrund", label: "Beschriftungsfarbe",
    theme: "Theme verwenden", missing: "Zurzeit nicht verfügbar", order: "Switch-Reihenfolge",
    remove: "Entfernen", drag: "Zum Sortieren ziehen", upOrder: "Nach oben", downOrder: "Nach unten",
    port: "Port", up: "Verbunden", down: "Kein Link", unknown: "Linkstatus unbekannt",
    controlHint: "Um Helligkeit oder Modus zu ändern, wähle diesen Switch auch in der Integration aus.",
    readOnlyControls: "Switch-Einstellungen sind zurzeit schreibgeschützt.",
    noColor: "Farbe nicht verfügbar", brightness: "Helligkeit", mode: "Farbe nach", breathing: "Breathing",
    network: "VLAN", speed: "Linkgeschwindigkeit", breath: "An", steady: "Aus", front: "Switchfront",
    palette: "LED-Farben", site: "Site", target: "Farbregel", color: "LED-Farbe", apply: "Farbe anwenden",
    impact: "Diese Farbregeln können auch für andere Switches dieser UniFi-Site gelten.",
    readOnly: "Farbänderungen sind zurzeit nicht verfügbar.",
    sending: "Farbe wird geändert…", sent: "Home Assistant hat die Änderung bestätigt.",
    failed: "Die Farbänderung ist fehlgeschlagen. Prüfe den Switch und versuche es erneut.",
  },
};

export function rackText(hass) {
  const language = hass?.locale?.language || hass?.language || "en";
  return locale[language.split("-")[0]] || locale.en;
}

const lookupCache = new WeakMap();

export function rackCatalog(hass) {
  const states = hass?.states;
  if (!states) return new Map();
  if (lookupCache.has(states)) return lookupCache.get(states);

  const switches = new Map();
  for (const [entity, state] of Object.entries(states)) {
    const catalog = state.attributes?.etherlighting_rack;
    if (!entity.startsWith("sensor.") || !Array.isArray(catalog?.switches)) continue;
    const available = state.state === "online";
    for (const device of catalog.switches) {
      if (typeof device?.id === "string" && !switches.has(device.id)) {
        switches.set(device.id, {device, catalog, entity, available});
      }
    }
  }
  lookupCache.set(states, switches);
  return switches;
}

export function rackSiteLabels(hass, switches) {
  const sites = new Map();
  for (const {entity, catalog} of switches.values()) {
    const site = catalog.site;
    if (!sites.has(site)) sites.set(site, new Set());
    sites.get(site).add(entity);
  }
  const labels = new Map();
  for (const [site, entities] of sites) {
    const names = new Map();
    for (const entity of entities) {
      const deviceId = hass?.entities?.[entity]?.device_id;
      names.set(entity, hass?.devices?.[deviceId]?.name_by_user);
    }
    for (const [entity, name] of names) {
      const nameIsUnique = name && [...names.values()].filter((value) => value === name).length === 1;
      labels.set(entity, entities.size === 1 ? site : `${site} · ${nameIsUnique ? name : entity}`);
    }
  }
  return labels;
}

export const themeColor = /^#[0-9a-f]{6}$/i;

export function rackConfig(config) {
  if (config.switches !== undefined && !Array.isArray(config.switches)) {
    throw new Error("Switches must be a list.");
  }
  const seen = new Set();
  const switches = (config.switches || []).map((item) =>
    typeof item === "string" ? {id: item} : item
  );
  for (const item of switches) {
    if (typeof item?.id !== "string" || !item.id || item.id !== item.id.trim() || seen.has(item.id)) {
      throw new Error("Select each switch once.");
    }
    if (["name", "model"].some((key) => item[key] !== undefined && typeof item[key] !== "string")) {
      throw new Error("Switch names and models must be text.");
    }
    seen.add(item.id);
  }
  for (const key of ["background", "label_color"]) {
    if (config[key] !== undefined && !themeColor.test(config[key])) {
      throw new Error("Enter colors as six-digit hex values.");
    }
  }
  return {...config, switches};
}

export function switchReference(device) {
  return {id: device.id, name: device.name, model: device.model};
}
