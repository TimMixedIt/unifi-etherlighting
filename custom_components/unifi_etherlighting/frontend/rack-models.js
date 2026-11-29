import {faceplate, faceplateStyles} from "./faceplate.js";

const fullWidth = 1240;
const faceHeight = 123;

// Geometry and printed numbers are from the front views in the Ubiquiti Tech Specs.
// https://techspecs.ui.com/unifi/switching (Professional Max & XG, Compact and Aggregation)
// Aliases are from https://static.ui.com/fingerprint/ui/public.json and controller model codes.
const fullBanks = [[104, 8], [432, 8], [760, 8]];
const uplinks = [1093, 1138];
const fullVents = [[103, 209], [320, 209], [537, 209], [754, 209], [971, 209]];

const max16 = {
  width: 912, banks: [[101, 8], [430, 8]], fiberX: [764, 810], vents: [],
  bands: [[591, 162, "2.5G"]], copperY: 48, fiberY: 61,
};
const max24 = {bands: [[760, 324, "2.5G"]]};
const max48 = {stacked: true, bands: [[754, 324, "2.5G"]]};
const hd24 = {fiberRows: 2, bands: [[104, 899, "2.5G"], [1004, 80, "10G"]]};
const xg8 = {
  width: 590, shell: "white", vents: [[60, 152], [220, 152], [380, 152]],
  banks: [[60, 8]], fiberX: [439, 487], bands: [[60, 324, "10G"]], copperY: 56, fiberY: 66,
};
const xg10 = {banks: [[632, 4], [812, 4], [994, 2]], bands: [[632, 444, "10G"]]};
const xg24 = {fiber: "sfp28", bands: [[104, 324, "2.5G"], [432, 652, "10G"]]};
const xg48 = {
  stacked: true, pairedLabels: true, fiber: "sfp28",
  bands: [[104, 324, "2.5G"], [432, 646, "10G"]],
};
const xgAggregation = {
  banks: [], fiberRows: 2, fiber: "sfp28",
  fiberX: Array.from({length: 16}, (_, index) => 535 + index * 40.3),
};

const models = [
  ["Max 16", ["USPM16", "USWED71"], max16],
  ["Max 16 PoE", ["USPM16P", "USWED70"], max16, [[12, "⁺"], [16, "⁺⁺"]]],
  ["Max 24", ["USPM24", "USWED5C"], max24],
  ["Max 24 PoE", ["USPM24P", "USWED5B"], {legacy: "max"}],
  ["Max 48", ["USPM48", "USWED5E"], max48],
  ["Max 48 PoE", ["USPM48P", "USWED5D"], max48, [[24, "⁺"], [32, "⁺⁺"], [40, "⁺"], [48, "⁺⁺"]]],
  ["HD 24", ["USPH24", "USWED73"], hd24],
  ["HD 24 PoE", ["USPH24P", "USWED72"], {legacy: "hd"}],
  ["XG 8 PoE", ["USPXG8P", "USWED76"], xg8, [[8, "⁺⁺"]]],
  ["XG 10 PoE", ["USPXG10P", "USWED77"], xg10, [[10, "⁺⁺⁺"]]],
  ["XG 24", ["USWPXG24", "USWED45"], xg24],
  ["XG 24 PoE", ["USWPXG24P", "USWED44"], xg24, [[24, "⁺⁺⁺"]]],
  ["XG 48", ["USWPXG48", "USWED43"], xg48],
  ["XG 48 PoE", ["USWPXG48P", "USWED42"], xg48, [[48, "⁺⁺⁺"]]],
  ["XG Aggregation", ["USWPXGAGG", "USWF003"], xgAggregation],
];

const profiles = new Map();
function modelKey(name) {
  return typeof name === "string" ? name.trim().toUpperCase().replace(/[\s-]+/g, "-") : "";
}
for (const [name, aliases, layout, poe = []] of models) {
  const modelName = "USW Pro " + name;
  const profile = {modelName, layout, poe, wordmark: "USW Pro " + name.split(" ")[0]};
  for (const alias of [modelName, "Switch Pro " + name, "Pro " + name, ...aliases]) {
    profiles.set(modelKey(alias), profile);
  }
}

export function rackModelName(model) {
  return profiles.get(modelKey(model))?.modelName || (typeof model === "string" ? model.trim() : "");
}

function phase(number) {
  // Match the existing plates' out-of-phase breathing curve.
  return ((number * 0.618034) % 1 * 0.56).toFixed(3);
}

function portButton({number, style, type, classes, shape, label = number}) {
  const portType = {rj45: "RJ45", sfpplus: "SFP+", sfp28: "SFP28"}[type];
  const portLabel = portType ? `Port ${number} · ${portType}` : `Port ${number}`;
  return `<button class="jack ${classes}" type="button" data-port="${number}" data-port-type="${type}"
    style="--phase:${phase(number)};${style}" aria-pressed="false" aria-label="${portLabel}">
    ${shape}<span class="port-number" aria-hidden="true">${label}</span>
  </button>`;
}

function copperBank([x, columns], first, layout, poe) {
  const rows = layout.stacked ? 2 : 1;
  const pitch = layout.stacked ? 40 : 40.4;
  const bankY = layout.stacked ? 23 : layout.copperY ?? 59;
  const housing = `<span class="profile-bank" style="--x:${x};--y:${bankY + 1};
    --w:${columns * pitch};--h:${rows === 2 ? 75 : 37}" aria-hidden="true"></span>`;
  const ports = Array.from({length: columns * rows}, (_, index) => {
    const number = first + index;
    const y = bankY + index % rows * 41;
    const location = rows === 1 ? "single" : index % 2 === 0 ? "top" : "bottom";
    const rating = poe.find(([last]) => number <= last)?.[1] || "";
    const label = layout.pairedLabels
      ? (location === "bottom" ? `${number - 1}/${number}${rating}` : "")
      : `${number}${rating}`;
    return portButton({
      number, style: `--x:${x + Math.floor(index / rows) * pitch};--y:${y}`,
      type: "rj45", classes: `profile-copper copper ${location}`, label,
      shape: '<span class="socket" aria-hidden="true"><span class="cavity"></span><span class="led"></span><span class="contacts"></span></span>',
    });
  });
  return housing + ports.join("");
}

function fiberBank(x, first, rows, type, y, pitch) {
  const stack = rows === 2;
  const shell = stack ? `<span class="profile-cage" style="--x:${x};--w:${pitch - 2}" aria-hidden="true"></span>` : "";
  const ports = Array.from({length: rows}, (_, row) => {
    const location = stack ? (row === 0 ? "top" : "bottom") : "single";
    return portButton({
      number: first + row, type, classes: `profile-fiber sfp ${location}`,
      style: `--x:${x};--y:${stack ? 24 + row * 40 : y};--w:${pitch - 2}`,
      shape: `<span class="mouth" aria-hidden="true"><span class="springs"></span><span class="slot"></span></span>
        ${stack ? "" : '<span class="latch" aria-hidden="true"></span>'}
        <span class="profile-light" aria-hidden="true"><span class="led"></span></span>`,
    });
  });
  return shell + ports.join("");
}

function profilePlate({layout, poe, wordmark}) {
  const {
    width = fullWidth, shell = "silver", banks = fullBanks, vents = fullVents,
    fiber = "sfpplus", fiberX = uplinks, fiberY = 68, bands = [],
  } = layout;
  let number = 1;
  const copper = banks.map((bank) => {
    const markup = copperBank(bank, number, layout, poe);
    number += bank[1] * (layout.stacked ? 2 : 1);
    return markup;
  }).join("");
  const rows = layout.fiberRows ?? (layout.stacked ? 2 : 1);
  const fiberPitch = fiberX.length > 2 ? 40.3 : 44;
  const optical = fiberX.map((x, column) =>
    fiberBank(x, number + column * rows, rows, fiber, fiberY, fiberPitch)
  ).join("");
  const speedBands = [...bands, [
    fiberX[0], fiberX.at(-1) - fiberX[0] + fiberPitch - 2, fiber === "sfp28" ? "25G" : "10G",
  ]];
  const decoration = shell === "white"
    ? '<span class="profile-status"></span>'
    : `<span class="lcd"><span class="lcd-ring"></span><span class="lcd-dot tl"></span>
      <span class="lcd-dot tr"></span><span class="lcd-dot bl"></span><span class="lcd-dot br"></span></span>
      <span class="wordmark">${wordmark}${poe.length ? " <span>ϟ</span>" : ""}</span>`;
  return `<div class="rack rack-profile" data-shell="${shell}" style="--face-width:${width};--face-height:${faceHeight}">
    <div class="plate">
      <div aria-hidden="true">
        ${decoration}<span class="reset">RESET</span>
        ${vents.map(([x, w]) => `<span class="vent" style="--x:${x};--w:${w}"></span>`).join("")}
        ${speedBands.map(([x, w, speed]) =>
          `<span class="band" style="--x:${x};--w:${w}">${speed}</span>`).join("")}
      </div>
      ${copper}${optical}
    </div>
  </div>`;
}

function schematicPlate(ports) {
  const numbers = Array.isArray(ports) ? ports.map((port) => port?.number) : [];
  const valid = numbers.filter((number) => Number.isInteger(number) && number >= 1 && number <= 128);
  const jacks = [...new Set(valid)].sort((a, b) => a - b).map((number) => portButton({
    number, type: "unknown", style: "", classes: "schematic-port",
    shape: '<span class="schematic-light" aria-hidden="true"><span class="led"></span></span>',
  }));
  return `<div class="rack rack-schematic" data-schematic>${jacks.join("")}</div>`;
}

export function rackFaceplate(model, ports) {
  const profile = profiles.get(modelKey(model));
  const modelName = rackModelName(model);
  if (!profile) return {markup: schematicPlate(ports), modelName, schematic: true};
  const markup = profile.layout.legacy ? faceplate(profile.layout.legacy) : profilePlate(profile);
  return {markup, modelName, schematic: false};
}

export const rackFaceplateStyles = `
  ${faceplateStyles}
  .rack-profile .plate {
    width: calc(var(--face-width) * var(--u));
    aspect-ratio: var(--face-width) / var(--face-height);
  }
  .rack-profile .vent { width: calc(var(--w) * var(--u)); }
  .rack-profile .reset { left: auto; right: calc(20 * var(--u)); }
  .rack-profile[data-shell="white"] .plate {
    background: linear-gradient(#fff, #f5f5f5 48%, #e5e5e5);
    border-radius: calc(28 * var(--u));
  }
  .profile-status {
    position: absolute; top: calc(56 * var(--u)); left: calc(35 * var(--u));
    width: calc(8 * var(--u)); aspect-ratio: 1; border-radius: 50%;
    background: #00a7ee; box-shadow: 0 0 calc(4 * var(--u)) #25b8ff9c;
  }
  .profile-bank, .profile-cage {
    position: absolute; left: calc(var(--x) * var(--u)); width: calc(var(--w) * var(--u));
    border-radius: calc(1.5 * var(--u));
  }
  .profile-bank {
    top: calc(var(--y) * var(--u)); height: calc(var(--h) * var(--u));
    background: #888a8b; border: calc(1 * var(--u)) solid #4b5055;
    box-shadow: 0 .6px 0 #fff9;
  }
  .profile-copper.top, .profile-copper.bottom { height: calc(41 * var(--u)); }
  .profile-copper.top .port-number { top: calc(-9 * var(--u)); }
  .profile-copper.bottom .socket { transform: rotate(180deg); }
  .profile-copper.bottom .port-number { top: calc(34 * var(--u)); }
  .profile-cage {
    top: calc(23 * var(--u)); height: calc(70 * var(--u));
    background: linear-gradient(#45484a 0 40%, #d7dade 45% 55%, #45484a 60% 100%);
    box-shadow: inset 0 0 0 calc(.8 * var(--u)) #444850, 0 .5px 0 #ffffffa0;
  }
  .rack-profile .profile-fiber {
    top: calc(var(--y) * var(--u)); height: calc(41 * var(--u));
    width: calc(var(--w) * var(--u));
  }
  .rack-profile .profile-fiber .mouth {
    top: 0; height: calc(28 * var(--u));
    border: calc(1.3 * var(--u)) ridge #a7adb2;
  }
  .rack-profile .profile-fiber.bottom .mouth { transform: rotate(180deg); }
  .rack-profile .profile-fiber.single .latch { top: calc(26 * var(--u)); }
  .rack-profile .profile-fiber[data-port-type="sfp28"] .mouth {
    background:
      linear-gradient(90deg, #202428 12%, transparent 18% 82%, #202428 88%),
      linear-gradient(#22252a, #060809 36% 70%, #565b61);
  }
  .profile-fiber .profile-light {
    position: absolute; left: calc(18 * var(--u)); top: calc(-12 * var(--u));
    width: calc(6 * var(--u)); height: calc(6 * var(--u));
    background: #e3e6e8; box-shadow: 0 0 0 calc(.5 * var(--u)) #626970;
  }
  .profile-fiber.top .profile-light, .profile-fiber.bottom .profile-light {
    height: calc(4 * var(--u)); box-shadow: none;
  }
  .profile-fiber.top .profile-light {
    left: calc(6 * var(--u)); top: calc(30 * var(--u));
    clip-path: polygon(50% 0, 100% 100%, 0 100%);
  }
  .profile-fiber.bottom .profile-light {
    left: auto; right: calc(6 * var(--u)); top: calc(-10 * var(--u));
    clip-path: polygon(0 0, 100% 0, 50% 100%);
  }
  .rack-profile .profile-fiber .port-number { top: calc(34 * var(--u)); }
  .rack-profile .profile-fiber.top .port-number { top: calc(-8 * var(--u)); }
  .rack-schematic {
    display: grid; grid-template-columns: repeat(auto-fill, minmax(min(32px, 10%), 1fr));
    gap: 4px; min-height: 34px; padding: 7px;
    border: 1px dashed var(--divider-color, #aeb5bc88); border-radius: 5px;
  }
  .rack-schematic[data-zoomed] { min-width: 0; }
  .rack-schematic .schematic-port {
    --u: 1px;
    position: relative; inset: auto; display: grid; grid-template-columns: 5px auto;
    place-content: center; align-items: center; gap: 3px;
    width: 100%; height: 26px; padding: 2px;
    color: inherit; background: var(--divider-color, #aeb5bc28);
  }
  .rack-schematic .schematic-port:focus-visible,
  .rack-schematic .schematic-port[aria-pressed="true"] { outline-color: currentColor; }
  .rack-schematic .port-number { position: static; font: 600 9px/1 system-ui, sans-serif; }
  .rack-schematic .schematic-light {
    position: relative; width: 5px; height: 5px; border-radius: 50%; background: #7f88919c;
  }
  .rack-schematic .led { inset: 0; border-radius: 50%; background: var(--color); }
`;
