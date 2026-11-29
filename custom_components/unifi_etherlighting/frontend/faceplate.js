const models = {
  hd: {
    name: "Pro HD 24 PoE",
    shortName: "USW Pro HD",
    groups: [
      [1, 8, 103, "⁺⁺"],
      [9, 8, 432, "⁺⁺"],
      [17, 8, 761, "⁺⁺"],
    ],
    // Two stacked 1×2 cages (25 over 26, 27 over 28), measured on the front photo.
    sfp: {stacked: true, cages: [[1092, 25, 26], [1138, 27, 28]]},
  },
  max: {
    name: "Pro Max 24 PoE",
    shortName: "USW Pro Max",
    groups: [
      [1, 8, 103, "⁺"],
      [9, 8, 432, "⁺⁺"],
      [17, 8, 761, "⁺⁺"],
    ],
    // Two single cages side by side, square status LED above each.
    sfp: {stacked: false, cages: [[1093, 25], [1138, 26]]},
  },
};

export { models };

// Ports on the hardware breathe with the same period but out of phase (spread ≈ 0.56 of a cycle
// in the Pro Max recording). ponytail: fixed golden-ratio pattern, the real phases are unknown.
const breathPhase = (number) => ((number * 0.618034) % 1 * 0.56).toFixed(3);

function jack(number, x, poe) {
  return `<button class="jack copper" type="button" data-port="${number}"
    style="--x:${x};--y:59;--phase:${breathPhase(number)}" aria-pressed="false" aria-label="Port ${number}">
    <span class="socket" aria-hidden="true"><span class="cavity"></span>
      <span class="led"></span><span class="contacts"></span>
    </span>
    <span class="port-number" aria-hidden="true">${number}${poe}</span>
  </button>`;
}

// SFP+ port: cage opening, light pipe and label. `place` is "upper"/"lower" (Pro HD) or "single" (Pro Max).
function sfp(number, x, place) {
  return `<button class="jack sfp ${place}" type="button" data-port="${number}"
    style="--x:${x};--phase:${breathPhase(number)}" aria-pressed="false" aria-label="Port ${number}">
    <span class="mouth" aria-hidden="true"><span class="springs"></span><span class="slot"></span></span>
    ${place === "single" ? '<span class="latch" aria-hidden="true"></span>' : ""}
    <span class="pipe" aria-hidden="true"><span class="led"></span></span>
    <span class="port-number" aria-hidden="true">${number}</span>
  </button>`;
}

export function faceplate(modelKey) {
  const model = models[modelKey];
  const copper = model.groups.flatMap(([first, length, x, poe]) =>
    Array.from({length}, (_, offset) =>
      jack(first + offset, x + offset * 40.4, poe)
    )
  ).join("");
  const fiber = model.sfp.cages.map(([x, top, bottom]) => model.sfp.stacked
    ? `<span class="sfp-cage" style="--x:${x}" aria-hidden="true"><span class="divider"></span></span>
       ${sfp(top, x, "upper")}${sfp(bottom, x, "lower")}`
    : sfp(top, x, "single")
  ).join("");
  const banks = [103, 432, 761].map(x =>
    `<span class="bank" style="--x:${x}"></span>`
  ).join("");
  const vents = [103, 320, 537, 754, 971].map(x =>
    `<span class="vent" style="--x:${x}"></span>`
  ).join("");
  const bands = modelKey === "hd" ? [[103, 899, "2.5G"], [1006, 77, "10G"]]
    : [[762, 321, "2.5G"]];
  bands.push([1092, 88, "10G"]);
  return `<div class="rack" data-model="${modelKey}">
    <div class="plate">
      <div aria-hidden="true">
        ${vents}${banks}
        <span class="lcd"><span class="lcd-ring"></span><span class="lcd-dot tl"></span>
          <span class="lcd-dot tr"></span><span class="lcd-dot bl"></span><span class="lcd-dot br"></span>
        </span>
        <span class="wordmark">${model.shortName} <span>ϟ</span></span>
        <span class="reset">RESET</span>
        ${bands.map(([x, width, label]) =>
          `<span class="band" style="--x:${x};--w:${width}">${label}</span>`).join("")}
      </div>
      ${copper}${fiber}
    </div>
  </div>`;
}

export const faceplateStyles = `
  .rack { container-type: inline-size; }
  .rack[data-zoomed] { min-width: 760px; }
  .plate {
    --u: 0.080645cqw;
    position: relative; isolation: isolate; aspect-ratio: 1240 / 123;
    border-radius: calc(2.8 * var(--u));
    background:
      linear-gradient(103deg, #28292312, transparent 38%, #fff1 72%, #383f4610),
      repeating-linear-gradient(0deg, #ffffff0b 0 .4px, transparent .4px 1.5px),
      linear-gradient(180deg, #e3e4e7 0%, #c9c9ca 4%, #c3c4c6 43%, #afb1b3 100%);
    box-shadow:
      inset 0 calc(1.8 * var(--u)) calc(1.5 * var(--u)) #fff,
      inset 0 calc(-2.1 * var(--u)) calc(1.4 * var(--u)) #515760,
      inset calc(1.4 * var(--u)) 0 calc(1 * var(--u)) #454b54,
      inset calc(-1.4 * var(--u)) 0 calc(1 * var(--u)) #626876,
      0 3px 4px #0009, 0 11px 18px -9px #000c;
    color: #22262a; font-family: Arial, sans-serif;
  }
  .vent, .bank, .band, .jack { position: absolute; left: calc(var(--x) * var(--u)); }
  .vent {
    top: calc(8 * var(--u)); width: calc(209 * var(--u)); height: calc(4.4 * var(--u));
    border-radius: calc(1.5 * var(--u)); background: linear-gradient(#08090b, #25282c);
    box-shadow: 0 1px 0 #fff8;
  }
  .bank {
    top: calc(58 * var(--u)); width: calc(324 * var(--u)); height: calc(36.2 * var(--u));
    border: calc(1.3 * var(--u)) solid #4b5055; border-radius: calc(1.5 * var(--u));
    background: #888a8b; box-shadow: 0 .7px 0 #ffffff90;
  }
  .band {
    top: calc(109 * var(--u)); width: calc(var(--w) * var(--u)); height: calc(5.4 * var(--u));
    background: #686f7866; color: #f8f8f8; text-align: center;
    font: 600 calc(4.7 * var(--u)) / 1.15 Arial, sans-serif;
    letter-spacing: calc(.18 * var(--u));
  }
  .lcd {
    position: absolute; top: calc(28 * var(--u)); left: calc(15 * var(--u));
    width: calc(65 * var(--u)); height: calc(65 * var(--u));
    border: calc(1 * var(--u)) solid #3e4552;
    border-radius: calc(5.5 * var(--u));
    background:
      linear-gradient(133deg, #fff2 0%, #fff0 52%),
      linear-gradient(90deg, transparent 48%, #3f83d977 50%, transparent 52%),
      linear-gradient(transparent 48%, #2865c565 50%, transparent 52%),
      radial-gradient(ellipse at 52% 53%, #192942, #090e19 78%);
    box-shadow: inset 0 0 0 calc(2.2 * var(--u)) #050910, 0 1px 0 #e0e4eae0;
  }
  .lcd-ring {
    position: absolute; inset: 26%;
    border: calc(1 * var(--u)) solid #4d82d0; border-radius: 50%;
    background: radial-gradient(circle, #526579 7%, #dedfe0 10% 27%, #16233a 31% 60%, #121b28 61%);
  }
  .lcd-dot {
    display: block; position: absolute; width: 13%; height: 13%;
    border: calc(.85 * var(--u)) solid #b4c3da; border-radius: 30%;
    background: radial-gradient(circle, #4a82cb, #151e2a 70%); box-shadow: 0 0 calc(3.3 * var(--u)) #539bf48c;
  }
  .lcd-dot.tl { left: 15%; top: 15%; }
  .lcd-dot.tr { right: 15%; top: 15%; }
  .lcd-dot.bl { left: 15%; bottom: 15%; border-radius: 50%; }
  .lcd-dot.br { right: 15%; bottom: 15%; border-radius: 50%; }
  .wordmark, .reset { position: absolute; font-weight: 700; white-space: nowrap; }
  .wordmark { top: calc(100 * var(--u)); left: calc(18 * var(--u)); font-size: calc(7.3 * var(--u)); }
  .wordmark span {
    display: inline-grid; place-items: center; color: #dce0e2; background: #27292b;
    border-radius: 50%; width: calc(8 * var(--u)); aspect-ratio: 1; font-size: calc(6.6 * var(--u));
  }
  .reset { top: calc(102 * var(--u)); left: calc(1196 * var(--u)); font-size: calc(5.4 * var(--u)); }
  .reset::before {
    content: ""; display: inline-block; vertical-align: middle; margin-right: calc(3 * var(--u));
    width: calc(5.5 * var(--u)); aspect-ratio: 1; border-radius: 50%; background: #25292c;
  }
  .jack {
    top: calc(var(--y) * var(--u)); width: calc(40.4 * var(--u)); height: calc(47 * var(--u));
    border: 0; padding: 0; background: none; color: #23272c; font: inherit;
    cursor: pointer; outline-offset: calc(-1.5 * var(--u)); border-radius: calc(1.5 * var(--u));
    --intensity: 0; --color: white;
  }
  .rack[data-overview] .jack { pointer-events: none; }
  .jack:focus-visible, .jack[aria-pressed="true"] {
    outline: max(1px, calc(1.8 * var(--u))) solid #fff; z-index: 2;
  }
  .socket {
    position: absolute; top: calc(2.5 * var(--u)); left: calc(2.6 * var(--u));
    width: calc(35.2 * var(--u)); height: calc(29.4 * var(--u));
    background: linear-gradient(145deg, #d1d2d1, #6b6d6c 15%, #7f8282 80%, #dbdbd9);
    border: calc(1 * var(--u)) solid #454b50;
    box-shadow: inset 0 0 0 calc(.8 * var(--u)) #ececeb8a, inset 0 0 calc(2.5 * var(--u)) #15171b;
  }
  .cavity, .led, .contacts { position: absolute; display: block; }
  .cavity, .copper .led {
    inset: 6% 6% 10%;
    clip-path: polygon(2% 29%, 21% 29%, 21% 15%, 34% 15%, 34% 2%, 66% 2%,
      66% 15%, 79% 15%, 79% 29%, 98% 29%, 98% 100%, 2% 100%);
  }
  .cavity {
    background: linear-gradient(90deg, #12161c, transparent 15% 85%, #141921),
      linear-gradient(#161a20 30%, #1b2028 69%, #4b5058 84%, #656971);
  }
  /* Lit RJ45 (ui.com renders): evenly tinted housing, round near-white hotspot top centre,
     bright seam along the bottom edge. */
  .led {
    opacity: var(--intensity);
    background:
      radial-gradient(circle at 50% 24%, color-mix(in srgb, var(--color), white 88%) 0 11%,
        color-mix(in srgb, var(--color), white 45%) 19%, transparent 34%),
      linear-gradient(180deg, color-mix(in srgb, var(--color), white 22%) 0%, var(--color) 50%,
        color-mix(in srgb, var(--color), #12151b 18%) 88%, color-mix(in srgb, var(--color), white 62%) 96%);
  }
  .jack[data-lit] .socket::after {
    position: absolute; content: ""; inset: 0;
    background:
      radial-gradient(ellipse at 12% 39%, color-mix(in srgb, var(--color), transparent 21%), transparent 30%),
      radial-gradient(ellipse at 88% 39%, color-mix(in srgb, var(--color), transparent 21%), transparent 30%);
    box-shadow: 0 0 calc(6 * var(--u)) color-mix(in srgb, var(--color), transparent 64%);
    pointer-events: none;
    opacity: var(--intensity);
  }
  .contacts {
    bottom: 9%; left: 18%; width: 64%; height: 30%;
    background: repeating-linear-gradient(100deg, #625343 0% 4%, #a29175 5% 9%,
      #e2d5bc 9.5% 11%, #22262a 11.5% 12.5%);
    transform: skewX(-5deg); opacity: .83;
  }
  .port-number {
    position: absolute; left: 0; right: 0; top: calc(37 * var(--u));
    text-align: center; font: 600 calc(6.3 * var(--u))/1 Arial, sans-serif;
  }
  /* SFP+: stamped metal cage, dark opening with card-edge slot, separate light pipe.
     Geometry in plate units, measured on the front photo (HD) and ui.com front render (Max). */
  .sfp, .sfp-cage { --w: 41; }
  .sfp.single { --w: 43; }
  .sfp { width: calc(var(--w) * var(--u)); }
  .sfp.upper { top: calc(14 * var(--u)); height: calc(44 * var(--u)); }
  .sfp.lower { top: calc(58 * var(--u)); height: calc(46 * var(--u)); }
  .sfp.single { top: calc(52 * var(--u)); height: calc(57 * var(--u)); }
  .sfp-cage {
    position: absolute; left: calc(var(--x) * var(--u)); top: calc(25 * var(--u));
    width: calc(var(--w) * var(--u)); height: calc(68 * var(--u));
    border-radius: calc(1 * var(--u));
    background: linear-gradient(90deg, #8d9196, #dcdee0 12% 88%, #8d9196);
    box-shadow: 0 0 0 calc(.9 * var(--u)) #3c4147, 0 calc(.8 * var(--u)) 0 calc(.9 * var(--u)) #ffffff9c;
  }
  .sfp-cage .divider {
    position: absolute; left: 0; right: 0; top: calc(28 * var(--u)); height: calc(10 * var(--u));
    background:
      linear-gradient(90deg, transparent 33%, #9a9ea3 33% 67%, transparent 67%) center / 100% 70% no-repeat,
      linear-gradient(#f2f3f3, #c6c9cc 45%, #aeb2b6);
    box-shadow: inset 0 calc(.6 * var(--u)) 0 #fff, inset 0 calc(-.6 * var(--u)) 0 #6d7279;
  }
  .mouth {
    position: absolute; left: calc(1.6 * var(--u)); right: calc(1.6 * var(--u));
    border-radius: calc(.6 * var(--u)); overflow: hidden;
    background:
      linear-gradient(90deg, #000a, transparent 14% 86%, #000a),
      linear-gradient(#3b3f44 0%, #121417 18%, #07080a 55%, #17191c 82%, #3e4246 100%);
    box-shadow: inset 0 0 0 calc(.7 * var(--u)) #1b1e22, inset 0 calc(2.4 * var(--u)) calc(2.2 * var(--u)) #000;
  }
  .sfp.upper .mouth { top: calc(12.5 * var(--u)); height: calc(27 * var(--u)); }
  .sfp.lower .mouth { top: calc(5.5 * var(--u)); height: calc(28.5 * var(--u)); }
  .sfp.single .mouth {
    left: 0; right: 0; top: calc(17 * var(--u)); height: calc(27 * var(--u));
    border-radius: calc(1.2 * var(--u));
    background:
      linear-gradient(90deg, transparent 46%, #2c2f33 47% 49%, transparent 50%),
      linear-gradient(90deg, #0008, transparent 14% 86%, #0008),
      linear-gradient(#4b4f54 0%, #2a2d31 22%, #34373b 60%, #4e5257 100%);
    box-shadow:
      inset 0 0 0 calc(.9 * var(--u)) #43484e, inset 0 0 0 calc(1.7 * var(--u)) #c3c6c9,
      inset 0 0 0 calc(2.3 * var(--u)) #2a2e33, inset 0 calc(3.6 * var(--u)) calc(2.6 * var(--u)) #000;
  }
  .springs, .slot { position: absolute; display: block; }
  .springs {
    left: 9%; right: 9%; top: 8%; height: 13%; opacity: .7;
    background: repeating-linear-gradient(90deg, #9da2a7 0 5%, #2a2d31 5% 10%);
  }
  .sfp.lower .springs { top: auto; bottom: 8%; }
  .slot {
    left: 24%; right: 24%; top: 44%; height: 17%;
    border-radius: calc(.4 * var(--u));
    background:
      repeating-linear-gradient(90deg, #a68c58 0 5%, #1d1f22 5% 10%),
      #1d1f22;
    background-size: 100% 38%, auto; background-repeat: no-repeat; background-position: 0 55%, 0 0;
    box-shadow: 0 0 0 calc(.6 * var(--u)) #565b61;
  }
  .sfp.single .slot { top: 40%; }
  .latch {
    position: absolute; left: 31%; width: 38%; top: calc(43 * var(--u)); height: calc(5.5 * var(--u));
    border-radius: 0 0 calc(1.4 * var(--u)) calc(1.4 * var(--u));
    background: linear-gradient(#e9eaeb 0 22%, #17191c 30%, #08090a);
  }
  .pipe {
    position: absolute; display: block; overflow: hidden;
    background: linear-gradient(#ffffff, #e3e5e8);
    box-shadow: 0 0 0 calc(.35 * var(--u)) #9aa0a6;
  }
  .sfp.single .pipe {
    left: calc(18.3 * var(--u)); top: calc(3 * var(--u));
    width: calc(6.4 * var(--u)); height: calc(6 * var(--u));
  }
  .sfp.upper .pipe, .sfp.lower .pipe {
    width: calc(5.4 * var(--u)); height: calc(4.6 * var(--u)); box-shadow: none;
  }
  .sfp.upper .pipe { left: calc(7.4 * var(--u)); top: calc(41.6 * var(--u)); clip-path: polygon(50% 0, 100% 100%, 0 100%); }
  .sfp.lower .pipe { left: calc(28.2 * var(--u)); top: calc(.4 * var(--u)); clip-path: polygon(0 0, 100% 0, 50% 100%); }
  .sfp .led {
    inset: 0;
    background: radial-gradient(circle, color-mix(in srgb, var(--color), white 55%), var(--color) 75%);
  }
  .sfp .port-number { top: 0; }
  .sfp.lower .port-number { top: calc(39 * var(--u)); }
  .sfp.single .port-number { top: calc(50.5 * var(--u)); }
  /* Measured on a Pro Max 24 PoE recording: 3.04 s cycle, linear ramp up and down in display
     brightness (no hold, sharp peak), RJ45 floor ≤ ~16 %. SFP+ LEDs breathe shallower (≈ 38 % floor,
     estimated through camera clipping). CSS opacity blends in display space, so a linear ramp matches. */
  .rack { --breath-floor: .1; }
  .sfp { --breath-floor: .38; }
  .rack[data-breathing] .led, .rack[data-breathing] .socket::after {
    animation: etherlighting-breath var(--breath-period, 3s) linear infinite;
    animation-delay: calc(var(--phase, 0) * var(--breath-period, 3s) * -1);
  }
  @keyframes etherlighting-breath {
    0%, 100% { opacity: calc(var(--intensity) * var(--breath-floor)); }
    50% { opacity: var(--intensity); }
  }
  @media (prefers-reduced-motion: reduce) {
    .rack[data-breathing] .led, .rack[data-breathing] .socket::after { animation: none; }
  }
`;
