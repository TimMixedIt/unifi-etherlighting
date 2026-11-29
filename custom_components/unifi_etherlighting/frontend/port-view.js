const hexColor = /^[0-9a-f]{6}$/i;

export function paintPorts(rack, jacks, ports, brightness, enabled, behavior) {
  rack.toggleAttribute("data-breathing", enabled && brightness > 0 && behavior === "breath");
  const intensity = Math.pow(brightness / 100, .7);
  let linked = 0;
  let known = 0;
  for (const jack of jacks) {
    const port = ports.get(Number(jack.dataset.port));
    if (typeof port?.up === "boolean") known += 1;
    if (port?.up === true) linked += 1;
    const lit = enabled && brightness > 0 && port?.up === true &&
      hexColor.test(port.color || "") && port.color !== "000000";
    jack.toggleAttribute("data-lit", lit);
    jack.style.setProperty("--color", lit ? `#${port.color}` : "white");
    jack.style.setProperty("--intensity", lit ? intensity : 0);
  }
  return {linked, known};
}

export function describePort(port, number, text, medium) {
  const name = [`${text.port} ${number}`, medium].filter(Boolean).join(" · ");
  if (port?.up === false) return `${name} · ${text.down}`;
  if (port?.up !== true) return `${name} · ${text.unknown}`;
  const speed = port.speed >= 1000 ? `${port.speed / 1000} Gb/s`
    : port.speed ? `${port.speed} Mb/s` : null;
  return [name, text.up, speed, port.network, port.color ? null : text.noColor]
    .filter(Boolean).join(" · ");
}

export function moreInfo(element, entityId) {
  element.dispatchEvent(new CustomEvent("hass-more-info", {
    detail: {entityId}, bubbles: true, composed: true,
  }));
}
